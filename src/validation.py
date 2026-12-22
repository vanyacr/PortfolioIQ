"""Strict parsing and row-level validation shared by both import paths."""

import csv
import io
import re
from datetime import datetime
from decimal import Decimal

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 25_000
MIN_DATE = "1900-01-01"
TICKER_ALIASES = {"TCS.NS": "TCS", "NSE:INFY": "INFY", "HDFCBANK-EQ": "HDFCBANK"}
ENGLISH_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class InputError(ValueError):
    pass


class RowError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def read_csv(payload, delimiter, required, *, max_rows=MAX_ROWS, max_columns=None):
    if not payload or len(payload) > MAX_BYTES:
        raise InputError("Choose a non-empty CSV up to 5 MiB.")
    try:
        decoded = payload.decode("utf-8-sig")
        if "\x00" in decoded:
            raise InputError("CSV cannot contain NUL bytes.")
        reader = csv.reader(io.StringIO(decoded, newline=""), delimiter=delimiter, strict=True)
        header = next(reader, [])
        if max_columns and len(header) > max_columns:
            raise InputError(f"CSV exceeds the {max_columns}-column limit.")
        keys = [re.sub(r"[^a-z0-9]+", "_", item.strip().lower()).strip("_") for item in header]
        if not all(keys) or len(set(keys)) != len(keys):
            raise InputError("CSV headers must be non-empty and unique after normalization.")
        missing = set(required) - set(keys)
        if missing:
            raise InputError("CSV is missing expected columns: " + ", ".join(sorted(missing)))
        rows = []
        width = len(keys)
        for cells in reader:
            if not cells:
                continue
            if len(rows) >= max_rows:
                raise InputError(f"CSV exceeds the {max_rows:,}-record limit.")
            if max_columns and len(cells) > max_columns:
                raise InputError(f"CSV exceeds the {max_columns}-column limit.")
            rows.append((reader.line_num, dict(zip(keys, cells)), len(cells) != width, cells))
        if not rows:
            raise InputError("CSV must contain at least one data record.")
        return rows
    except (UnicodeDecodeError, csv.Error) as error:
        raise InputError("Invalid CSV structure or UTF-8 encoding.") from error


def normalize_ticker(value):
    value = re.sub(r"\s+", "", value).upper()
    value = TICKER_ALIASES.get(value, value.removeprefix("NSE:").removesuffix(".NS").removesuffix("-EQ"))
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9&.-]{0,19}", value):
        raise RowError("invalid_ticker", "Ticker must be a valid NSE-style symbol.")
    return value


def parse_date(value, pattern, today):
    try:
        if pattern == "%d-%b-%Y":
            match = re.fullmatch(r"([0-9]{2})-([A-Za-z]{3})-([0-9]{4})", value)
            if match is None:
                raise ValueError
            day, month, year = match.groups()
            value = f"{year}-{ENGLISH_MONTHS.index(month.title()) + 1:02d}-{day}"
            date_pattern = "%Y-%m-%d"
        else:
            date_pattern = pattern
        if pattern == "%Y%m%d" and not re.fullmatch(r"[0-9]{8}", value):
            raise ValueError
        if pattern == "%Y-%m-%d" and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError
        if pattern in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
            separator = re.escape(pattern[2])
            if not re.fullmatch(rf"[0-9]{{1,2}}{separator}[0-9]{{1,2}}{separator}[0-9]{{4}}", value):
                raise ValueError
        parsed = datetime.strptime(value, date_pattern).date().isoformat()
    except ValueError as error:
        raise RowError("invalid_date", f"Invalid date. Expected {pattern}.") from error
    if not MIN_DATE <= parsed <= today:
        raise RowError("invalid_date", "Date is outside the supported range or in the future.")
    return parsed


def positive_number(value, decimal, grouping, field, scale=1, *, indian=False, decimal_places=6):
    separator = re.escape(grouping)
    grouped = (rf"[0-9]{{1,2}}(?:{separator}[0-9]{{2}})*{separator}[0-9]{{3}}"
               if indian else rf"[0-9]{{1,3}}(?:{separator}[0-9]{{3}})+")
    integer = rf"(?:[0-9]+|{grouped})"
    if not re.fullmatch(integer + rf"(?:{re.escape(decimal)}[0-9]{{1,{decimal_places}}})?", value):
        raise RowError("invalid_number", f"{field} must be a positive number in the source format.")
    number = Decimal(value.replace(grouping, "").replace(decimal, ".")) / scale
    minimum = Decimal(1).scaleb(-decimal_places)
    if not minimum <= number <= Decimal("1000000000"):
        raise RowError("invalid_number", f"{field} must be between {minimum:f} and 1,000,000,000.")
    return number


def require_inr(value):
    if value.upper() != "INR":
        raise RowError("unsupported_currency", "Only INR is supported.")
