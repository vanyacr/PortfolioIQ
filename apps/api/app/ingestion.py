"""Stateless CSV inspection and preview. Persistence reruns validation under an account lock."""

import csv
import hashlib
import io
import json
import re
from collections import defaultdict
from decimal import Decimal
from pathlib import PurePosixPath

from pydantic import ValidationError

from src.ingestion.adapters import ADAPTERS
from src.validation import InputError, RowError, parse_date, positive_number, read_csv

from .analytics import AccountingError, position_key, require_chronology
from .market import market_today
from .schemas import PriceInput, TradeFields

REQUIRED = ("owner", "ticker", "company", "sector", "transaction_type", "quantity",
            "unit_price", "currency", "transaction_date")
OPTIONAL = ("external_id", "fees")
ALIASES = {
    "external_id": ("trade_id", "order_id", "transaction_id", "reference", "execution_ref"),
    "owner": ("account_holder", "account", "investor", "holder", "client"),
    "ticker": ("symbol", "asset", "instrument", "scrip"),
    "company": ("name", "company_name", "security_name", "issuer"),
    "sector": ("industry", "sector_name", "classification"),
    "transaction_type": ("side", "action", "type", "direction"),
    "quantity": ("qty", "units", "shares", "lots"),
    "unit_price": ("price", "trade_price", "rate", "execution_price"),
    "currency": ("ccy", "iso"),
    "transaction_date": ("date", "trade_date", "executed_at"),
    "fees": ("fee", "commission", "brokerage"),
}
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d-%b-%Y", "%Y%m%d")
NUMBER_FORMATS = {"dot": (".", ","), "indian": (".", ","), "comma": (",", "."),
                  "space": (".", " "), "underscore": (".", "_")}
MAX_ROWS = 5000
MAX_COLUMNS = 120


def batch_filename(filename):
    return PurePosixPath((filename or "upload.csv").replace("\\", "/")).name[:160]


def headers_for(payload, delimiter):
    try:
        text = payload.decode("utf-8-sig")
        header = next(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True), [])
    except (UnicodeError, csv.Error) as error:
        raise InputError("Upload a UTF-8 CSV with valid quoting.") from error
    return [re.sub(r"[^a-z0-9]+", "_", field.lower()).strip("_") for field in header]


def inspect(payload):
    if not payload or len(payload) > 5 * 1024 * 1024:
        raise InputError("Choose a CSV up to 5 MiB.")
    options = {}
    for delimiter in (",", ";", "|", "\t"):
        try:
            header = headers_for(payload, delimiter)
        except InputError:
            continue
        if header and all(header) and len(set(header)) == len(header) <= MAX_COLUMNS:
            options[delimiter] = header
    for key, adapter in ADAPTERS.items():
        header = options.get(adapter.delimiter, [])
        if all(adapter.fields[column] in header for column in REQUIRED):
            return {"adapter": key, "source_name": adapter.name, "headers": header,
                    "mapping": adapter.fields, "delimiter": adapter.delimiter, "date_format": adapter.date_format}
    if not options or max(map(len, options.values())) < 2:
        raise InputError("Choose a UTF-8 CSV with distinct headers, valid quotes and up to 120 columns.")
    delimiter = max(options, key=lambda key: len(options[key]))
    header = options[delimiter]
    mapping = {}
    for field in (*REQUIRED, *OPTIONAL):
        mapping[field] = next((alias for alias in (field, *ALIASES[field]) if alias in header), "")
    return {"adapter": "generic", "source_name": "Generic CSV", "headers": header, "mapping": mapping,
            "delimiter": delimiter, "date_format": DATE_FORMATS[0]}


def _trade_values(raw, mapping, adapter, source_name, date_format, numbers):
    values = {field: raw.get(column, "").strip() for field, column in mapping.items()}
    if any(len(value) > 160 for value in values.values()):
        raise RowError("field_length", "Mapped fields must be at most 160 characters.")
    if values["currency"].upper() != "INR":
        raise RowError("unsupported_currency", "Only INR trades are supported.")
    decimal, grouping = (adapter.decimal, adapter.grouping) if adapter else NUMBER_FORMATS[numbers]
    indian = adapter is None and numbers == "indian"
    sides = adapter.sides if adapter else {"B": "BUY", "BUY": "BUY", "S": "SELL", "SELL": "SELL"}
    side = sides.get(values["transaction_type"].upper())
    if not side:
        raise RowError("invalid_side", "Use the source's supported BUY or SELL code.")
    fee = values.get("fees", "")
    if fee and not re.fullmatch(r"0+(?:" + re.escape(decimal) + r"0+)?", fee):
        fees = positive_number(fee, decimal, grouping, "Fees", indian=indian, decimal_places=8)
    else:
        fees = Decimal(0)
    result = TradeFields(
        owner=" ".join(values["owner"].split()), source=source_name, ticker=values["ticker"],
        company=" ".join(values["company"].split()), sector=" ".join(values["sector"].split()),
        transaction_type=side,
        quantity=positive_number(values["quantity"], decimal, grouping, "Quantity", indian=indian),
        unit_price=positive_number(values["unit_price"], decimal, grouping, "Unit price",
                                   scale=100 if adapter and adapter.name == "Quartz Wealth" else 1,
                                   indian=indian, decimal_places=8),
        fees=fees, currency="INR",
        transaction_date=parse_date(values["transaction_date"], date_format, market_today().isoformat()),
    ).model_dump()
    external = values.get("external_id") or None
    if external:
        result.update(external_id=external, identity_kind="external", identity_key=external)
    else:
        fields = ("owner", "ticker", "transaction_type", "quantity", "unit_price", "fees", "transaction_date")
        identity = [format(result[field].normalize(), "f") if isinstance(result[field], Decimal)
                    else str(result[field]) for field in fields]
        fingerprint = hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()
        result.update(external_id=None, identity_kind="fingerprint", identity_key=fingerprint)
    return result


def parse_trades(payload, portfolio_id, options):
    specification = inspect(payload)
    adapter_key = options.get("adapter") or specification["adapter"]
    adapter = ADAPTERS.get(adapter_key)
    if not adapter and adapter_key != "generic":
        raise InputError("Choose a supported CSV format.")
    if adapter:
        mapping, delimiter, date_format = adapter.fields, adapter.delimiter, adapter.date_format
        source_name = adapter.name
    else:
        mapping = options.get("mapping") or specification["mapping"]
        date_format = options.get("date_format", DATE_FORMATS[0])
        delimiter = options.get("delimiter", specification["delimiter"])
        source_name = options.get("source_name", "").strip() if isinstance(options.get("source_name", ""), str) else ""
        source_name = source_name or "Generic CSV"
        if not isinstance(mapping, dict):
            raise InputError("Map the columns in your CSV to the required fields.")
        mapping = {field: mapping.get(field, "") for field in (*REQUIRED, *OPTIONAL)}
    numbers = options.get("number_format", "dot")
    if (date_format not in DATE_FORMATS or delimiter not in (",", ";", "|", "\t")
            or numbers not in NUMBER_FORMATS or not 1 <= len(source_name) <= 80):
        raise InputError("Choose a supported date format, number format, delimiter and source label.")
    if any(not isinstance(column, str) for column in mapping.values()):
        raise InputError("Choose one CSV header for each mapped field.")
    mapped = [column for column in mapping.values() if column]
    if len(mapped) != len(set(mapped)) or any(not mapping[field] for field in REQUIRED):
        raise InputError("Map each required field to a separate CSV column.")
    rows = read_csv(payload, delimiter, mapped, max_rows=MAX_ROWS, max_columns=MAX_COLUMNS)
    candidates, findings = [], []
    for line, raw, bad_width, _cells in rows:
        missing = [field for field in REQUIRED if not raw.get(mapping[field], "").strip()]
        try:
            if bad_width:
                raise RowError("row_width", "The row has a different number of fields than its header.")
            if missing:
                raise RowError("missing_required", "Missing fields: " + ", ".join(missing))
            normalized = _trade_values(raw, mapping, adapter, source_name, date_format, numbers)
            candidates.append({**normalized, "source_row": line, "portfolio_id": portfolio_id})
        except RowError as error:
            findings.append(finding(line, "rejected", error.code, str(error), missing))
        except ValidationError as error:
            first = error.errors(include_input=False, include_context=False)[0]
            field = ".".join(map(str, first["loc"])) or "trade"
            findings.append(finding(line, "rejected", "invalid_value", f"{field}: {first['msg']}", missing))
    candidates.sort(key=lambda row: (row["transaction_date"], row["source_row"]))
    return source_name, len(rows), candidates, findings


def finding(line, disposition, code, message, missing=None):
    return {"source_row": line, "disposition": disposition, "code": code,
            "message": message, "missing_fields": missing or []}


def checked_batch(candidates, findings, existing, securities):
    securities = dict(securities)
    positions, identities = defaultdict(list), {}
    balances = defaultdict(Decimal)
    next_id = max((row["sequence"] for row in existing), default=0)
    for row in existing:
        group = position_key(row)
        positions[group].append(row)
        balances[group] += row["quantity"] if row["transaction_type"] == "BUY" else -row["quantity"]
        identities[row["portfolio_id"], row["source"], row["identity_kind"], row["identity_key"]] = row
    accepted = []
    for candidate in candidates:
        next_id += 1
        row = {**candidate, "sequence": next_id}
        line, ticker = row["source_row"], row["ticker"]
        key = row["portfolio_id"], row["source"], row["identity_kind"], row["identity_key"]
        existing_row = identities.get(key)
        metadata = (row["company"], row["sector"])
        try:
            if ticker in securities and tuple(map(str.casefold, metadata)) != tuple(map(str.casefold, securities[ticker])):
                raise RowError("security_conflict", "Company or sector differs from the existing ticker record.")
            if existing_row is not None:
                compare = ("owner", "ticker", "transaction_type", "quantity", "unit_price", "fees", "transaction_date")
                if any(existing_row[field] != row[field] for field in compare):
                    raise RowError("identity_conflict", "This source ID already exists with different trade data.")
                findings.append(finding(line, "duplicate", "duplicate", "This trade already exists in the portfolio."))
                continue
            group = position_key(row)
            previous = positions[group]
            balance = balances[group] + (row["quantity"] if row["transaction_type"] == "BUY" else -row["quantity"])
            if balance < 0 or (previous and row["transaction_date"] < previous[-1]["transaction_date"]):
                require_chronology([*previous, row])
            balances[group] = balance
        except (RowError, AccountingError) as error:
            findings.append(finding(line, "rejected", getattr(error, "code", "oversell"), str(error)))
            continue
        if previous and row["transaction_date"] < previous[-1]["transaction_date"]:
            previous.append(row)
            previous.sort(key=lambda item: (item["transaction_date"], item["sequence"]))
        else:
            previous.append(row)
        identities[key] = row
        securities[ticker] = metadata
        accepted.append(row)
    return accepted, sorted(findings, key=lambda item: item["source_row"])


def batch_counts(processed, accepted, findings):
    return {
        "processed": processed, "accepted": len(accepted),
        "rejected": sum(row["disposition"] == "rejected" for row in findings),
        "duplicates": sum(row["disposition"] == "duplicate" for row in findings),
        "missing": sum(bool(row["missing_fields"]) for row in findings),
    }


def parse_prices(payload):
    fields = ("ticker", "price_date", "close_price", "currency")
    rows = read_csv(payload, ",", fields, max_rows=MAX_ROWS, max_columns=MAX_COLUMNS)
    accepted, findings = [], []
    for line, raw, bad_width, _cells in rows:
        try:
            if bad_width:
                raise RowError("row_width", "The row has a different number of fields than its header.")
            values = {field: raw.get(field, "").strip() for field in fields}
            values["close_price"] = positive_number(values["close_price"], ".", ",", "Close price", decimal_places=8)
            accepted.append({**PriceInput(**values).model_dump(), "source_row": line})
        except (RowError, ValidationError) as error:
            message = str(error) if isinstance(error, RowError) else "Check ticker, ISO date, INR and positive price."
            findings.append(finding(line, "rejected", getattr(error, "code", "invalid_price"), message))
    return accepted, findings
