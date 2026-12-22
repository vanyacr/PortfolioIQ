"""Extract, normalize, validate and commit one batch with its audit trail."""

import hashlib
import json
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import PurePosixPath

from src.ingestion.adapters import ADAPTERS, OPTIONAL_FIELDS, PRICE_FIELDS
from src.validation import (
    RowError, normalize_ticker, parse_date, positive_number, read_csv, require_inr,
)


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_trade(values, source, adapter, today):
    require_inr(values["currency"])
    side = adapter.sides.get(values["transaction_type"].upper())
    if side is None:
        raise RowError("invalid_side", "Unsupported transaction type for this source.")
    quantity = positive_number(values["quantity"], adapter.decimal, adapter.grouping, "Quantity")
    price = positive_number(
        values["unit_price"], adapter.decimal, adapter.grouping, "Unit price",
        scale=100 if source == "quartz" else 1,
    )
    day = parse_date(values["transaction_date"], adapter.date_format, today)
    ticker = normalize_ticker(values["ticker"])
    owner = " ".join(values["owner"].split())
    external = values["external_id"] or None
    trade = (owner, ticker, side, quantity, price, day)
    fingerprint_values = (owner, ticker, side, format(quantity.normalize(), "f"),
                          format(price.normalize(), "f"), day)
    fingerprint = hashlib.sha256(json.dumps(fingerprint_values, ensure_ascii=False).encode()).hexdigest()
    return (("external" if external else "fingerprint", external or fingerprint), trade)


class Inventory:
    """Check chronological balances for each owner, broker and security."""

    def __init__(self, existing):
        self.dates = defaultdict(list)
        self.movements = defaultdict(list)
        self.balances = defaultdict(Decimal)
        for trade in existing:
            self.add(trade)

    def add(self, trade):
        owner, ticker, side, quantity, _price, day = trade
        key = (owner, ticker)
        dates, movements = self.dates[key], self.movements[key]
        movement = quantity if side == "BUY" else -quantity
        balance = self.balances[key] + movement
        if balance < 0:
            raise RowError("oversell", "Sell exceeds holdings for this owner, source and ticker.")
        if not dates or day >= dates[-1]:
            dates.append(day)
            movements.append(movement)
        else:
            index = bisect_right(dates, day)
            running = self.balances[key]
            # Walk back to the insertion point, checking every affected balance.
            for later_movement in reversed(movements[index:]):
                running -= later_movement
                if running + movement < 0:
                    raise RowError("oversell", "Backdated trade would create a negative historical holding.")
            dates.insert(index, day)
            movements.insert(index, movement)
        self.balances[key] = balance


def _prepare(payload, delimiter, mapping, transform):
    required = [header for field, header in mapping.items() if field not in OPTIONAL_FIELDS]
    rows = read_csv(payload, delimiter, required)
    prepared, findings = [], []
    missing_rows = 0
    missing_fields = Counter()
    for line, raw, bad_width, cells in rows:
        values = {field: raw.get(header, "").strip() for field, header in mapping.items()}
        missing = [field for field, value in values.items() if not value and field not in OPTIONAL_FIELDS]
        missing_rows += bool(missing)
        missing_fields.update(missing)
        raw_json = json.dumps(cells if bad_width else raw, ensure_ascii=False)
        try:
            if bad_width:
                raise RowError("row_width", "Record has a different number of fields than the header.")
            if missing:
                raise RowError("missing_required", "Missing required fields: " + ", ".join(missing))
            if any(len(value) > 200 for value in values.values()):
                raise RowError("field_length", "Mapped fields must be at most 200 characters.")
            prepared.append((line, values, raw_json, transform(values)))
        except RowError as error:
            findings.append((line, "rejected", error.code, str(error), raw_json))
    return len(rows), (missing_rows, missing_fields), prepared, findings


def _record_batch(connection, filename, payload, source, kind, processed, missing, prepared, findings, load):
    missing_rows, missing_fields = missing
    now = timestamp()
    filename = PurePosixPath(filename.replace("\\", "/")).name[:255] or "upload.csv"
    run_id = connection.exec_driver_sql("""
        INSERT INTO ingestion_runs (source, kind, filename, file_sha256, ingested_at,
                                    processed, accepted, rejected, duplicates, missing_rows)
        VALUES (?, ?, ?, ?, ?, 0, 0, 0, 0, 0)
    """, (source, kind, filename, hashlib.sha256(payload).hexdigest(), now)).lastrowid
    accepted = 0
    for line, values, raw, normalized in prepared:
        try:
            if load(line, values, normalized, run_id, now):
                accepted += 1
            else:
                findings.append((line, "duplicate", "duplicate", "Record already imported.", raw))
        except RowError as error:
            findings.append((line, "rejected", error.code, str(error), raw))
    if findings:
        connection.exec_driver_sql("""
            INSERT INTO validation_errors (run_id, source_row, disposition, code, message, raw_json)
            VALUES (?, ?, ?, ?, ?, ?)
        """, [(run_id, *finding) for finding in findings])
    if missing_fields:
        connection.exec_driver_sql(
            "INSERT INTO missing_field_counts VALUES (?, ?, ?)",
            [(run_id, field, count) for field, count in sorted(missing_fields.items())],
        )
    duplicates = sum(finding[1] == "duplicate" for finding in findings)
    rejected = len(findings) - duplicates
    connection.exec_driver_sql("""
        UPDATE ingestion_runs SET processed=?, accepted=?, rejected=?, duplicates=?, missing_rows=?
        WHERE id=?
    """, (processed, accepted, rejected, duplicates, missing_rows, run_id))
    return dict(run_id=run_id, processed=processed, accepted=accepted, rejected=rejected,
                duplicates=duplicates, missing_rows=missing_rows)


def ingest_transactions(db, payload, source, filename, *, today=None):
    adapter = ADAPTERS[source]
    today = today or date.today().isoformat()
    processed, missing, prepared, findings = _prepare(
        payload, adapter.delimiter, adapter.fields,
        lambda values: normalize_trade(values, source, adapter, today),
    )
    prepared.sort(key=lambda item: (item[3][1][-1], item[0]))
    with db.write() as connection:
        connection.exec_driver_sql("INSERT OR IGNORE INTO data_sources VALUES (?, ?)", (source, adapter.name))
        ledger = connection.exec_driver_sql("""
            SELECT t.identity_kind, t.transaction_id, o.name, t.ticker, t.transaction_type,
                   t.quantity, t.unit_price, t.transaction_date
            FROM transactions t JOIN owners o ON o.id=t.owner_id
            WHERE t.source=? ORDER BY t.transaction_date, t.id
        """, (source,))
        existing = {
            (kind, identity): (owner, ticker, side, Decimal(str(quantity)), Decimal(str(price)), day)
            for kind, identity, owner, ticker, side, quantity, price, day in ledger
        }
        inventory = Inventory(existing.values())
        owners = dict(connection.exec_driver_sql("SELECT name, id FROM owners").fetchall())
        securities = {
            ticker: (company, sector)
            for ticker, company, sector in connection.exec_driver_sql("SELECT ticker, company, sector FROM securities")
        }

        def load(line, values, normalized, run_id, now):
            identity, trade = normalized
            owner, ticker, side, quantity, price, day = trade
            metadata = (" ".join(values["company"].split()), " ".join(values["sector"].split()))
            canonical = securities.get(ticker)
            if canonical and tuple(map(str.casefold, canonical)) != tuple(map(str.casefold, metadata)):
                raise RowError("security_conflict", "Company or sector conflicts with the existing ticker master.")
            if identity in existing:
                if existing[identity] != trade:
                    raise RowError("identity_conflict", "Source transaction ID already exists with different trade data.")
                return False
            inventory.add(trade)
            if owner not in owners:
                owners[owner] = connection.exec_driver_sql("INSERT INTO owners(name) VALUES (?)", (owner,)).lastrowid
            if canonical is None:
                connection.exec_driver_sql("INSERT INTO securities VALUES (?, ?, ?)", (ticker, *metadata))
                securities[ticker] = metadata
            connection.exec_driver_sql("""
                INSERT INTO transactions (identity_kind, transaction_id, external_id, source, owner_id,
                                          ticker, transaction_type, quantity, unit_price, currency,
                                          transaction_date, ingested_at, run_id, source_row)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'INR', ?, ?, ?, ?)
            """, (*identity, values["external_id"] or None, source, owners[owner], ticker, side,
                  format(quantity, "f"), format(price, "f"), day, now, run_id, line))
            existing[identity] = trade
            return True

        return _record_batch(connection, filename, payload, source, "transactions",
                             processed, missing, prepared, findings, load)


def ingest_prices(db, payload, filename, *, today=None):
    today = today or date.today().isoformat()

    def normalize(values):
        require_inr(values["currency"])
        return (normalize_ticker(values["ticker"]), parse_date(values["price_date"], "%Y-%m-%d", today),
                positive_number(values["close_price"], ".", ",", "Close price"))

    processed, missing, prepared, findings = _prepare(
        payload, ",", dict(zip(PRICE_FIELDS, PRICE_FIELDS)), normalize,
    )
    with db.write() as connection:
        tickers = set(connection.exec_driver_sql("SELECT ticker FROM securities").scalars())
        indexed = {
            (ticker, day): Decimal(str(price))
            for ticker, day, price in connection.exec_driver_sql("SELECT ticker, price_date, close_price FROM reference_prices")
        }

        def load(line, _values, normalized, run_id, _now):
            ticker, day, price = normalized
            if ticker not in tickers:
                raise RowError("unknown_ticker", "Import a valid trade for this ticker before loading prices.")
            key = ticker, day
            if key in indexed:
                if indexed[key] != price:
                    raise RowError("price_conflict", "A different price is already recorded for this ticker and date.")
                return False
            connection.exec_driver_sql("""
                INSERT INTO reference_prices (ticker, price_date, close_price, currency, run_id, source_row)
                VALUES (?, ?, ?, 'INR', ?, ?)
            """, (ticker, day, format(price, "f"), run_id, line))
            indexed[key] = price
            return True

        return _record_batch(connection, filename, payload, None, "prices",
                             processed, missing, prepared, findings, load)
