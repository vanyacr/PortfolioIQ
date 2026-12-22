"""Deterministic synthetic fixtures and local workspace bootstrap."""

import csv
import hashlib
import os
import random
from datetime import date
from pathlib import Path

from src.analytics import save_snapshot
from src.database import Database
from src.ingestion.adapters import ADAPTERS, PRICE_FIELDS
from src.ingestion.pipeline import ingest_prices, ingest_transactions
from src.validation import ENGLISH_MONTHS

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT / "data" / "samples"
LOCAL_DIR = Path(os.environ.get("PORTFOLIOIQ_DATA_DIR", ROOT / "data" / "local"))
SEED = 202512
OWNERS = ("Demo Owner A", "Demo Owner B", "Demo Owner C", "Demo Owner D")
SECURITIES = (
    ("TCS", "Tata Consultancy Services", "Technology", 3500),
    ("INFY", "Infosys", "Technology", 1460),
    ("HDFCBANK", "HDFC Bank", "Financials", 1540),
    ("ICICIBANK", "ICICI Bank", "Financials", 1035),
    ("RELIANCE", "Reliance Industries", "Energy", 1285),
    ("NTPC", "NTPC", "Energy", 315),
    ("SUNPHARMA", "Sun Pharmaceutical Industries", "Healthcare", 1280),
    ("TATAMOTORS", "Tata Motors", "Consumer Discretionary", 720),
)
SNAPSHOT_DATES = tuple(date(year, month, day).isoformat() for year in (2024, 2025)
                       for month, day in ((3, 31), (6, 30), (9, 30), (12, 31)))
PRICE_FILE = "synthetic_reference_prices.csv"


def trade_filename(source):
    return f"synthetic_{source}_trades.csv"


def write_csv(path, headers, rows, delimiter=","):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=delimiter, lineterminator="\n")
        writer.writerow(headers)
        writer.writerows(rows)


def generate_samples(directory=SAMPLE_DIR):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    universes = (
        (0, 1, 2, 3, 4, 5), (0, 1, 2, 4, 6, 7),
        (0, 2, 3, 4, 5, 6), (1, 2, 3, 4, 5, 7),
    )
    for index, (source, adapter) in enumerate(ADAPTERS.items()):
        rows = []
        sides = {value: key for key, value in adapter.sides.items()}
        for owner_index, owner in enumerate(OWNERS):
            for offset, security_index in enumerate(universes[index]):
                if (offset + owner_index + index) % 5 == 0:
                    continue
                ticker, company, sector, base = SECURITIES[security_index]
                quantity = rng.randint(4, 110)
                for step, (year, month, side, amount) in enumerate((
                    (2024, 1 + (offset + owner_index) % 8, "BUY", quantity),
                    (2025, 1 + (offset + index) % 8, "BUY", rng.randint(1, 42)),
                    (2025, 9 + offset % 4, "SELL", rng.randint(1, quantity)),
                )):
                    if step == 2 and (owner_index + offset) % 3 == 0:
                        continue
                    day = date(year, month, 3 + rng.randrange(23))
                    paise = base * rng.randrange(88, 122) + rng.randrange(100)
                    price = f"{paise / 100:,.2f}"
                    if source == "harbor":
                        price = price.translate(str.maketrans(",.", ".,"))
                    elif source == "meridian":
                        price = price.replace(",", " ")
                    elif source == "quartz":
                        price = f"{paise:_}"
                    alias = ticker
                    if step == 0:
                        alias = {"TCS": " tcs.ns ", "INFY": "nse:infy", "HDFCBANK": " HDFCBANK-EQ "}.get(ticker, ticker)
                    formatted_day = (
                        f"{day.day:02d}-{ENGLISH_MONTHS[day.month - 1]}-{day.year}"
                        if source == "meridian" else day.strftime(adapter.date_format)
                    )
                    rows.append([f"{source[:2].upper()}-{owner_index}{offset}{step}", owner, alias, company,
                                 sector, sides[side], str(amount), price, "INR", formatted_day])
        first = rows[0]
        rows.extend([
            [f"{source}-identical-legitimate", *first[1:]], first.copy(),
            [f"{source}-missing", "", *first[2:]],
            [f"{source}-bad-quantity", *first[1:6], "-5", *first[7:]],
            [f"{source}-bad-date", *first[1:9], "missing-date"],
            [f"{source}-bad-currency", *first[1:8], "USD", first[9]],
            [f"{source}-oversell", *first[1:5], sides["SELL"], "5000", *first[7:]],
        ])
        headers = [field.replace("_", " ").title() for field in adapter.fields.values()]
        write_csv(directory / trade_filename(source), headers, rows, adapter.delimiter)

    prices = []
    for index, day in enumerate(SNAPSHOT_DATES):
        for ticker, _, _, base in SECURITIES:
            if ticker == "SUNPHARMA" and index < 2:
                continue
            price = base * (0.94 + index * 0.035 + rng.randrange(-9, 10) / 100)
            prices.append((ticker, day, f"{price:.2f}", "INR"))
    write_csv(directory / PRICE_FILE, PRICE_FIELDS, prices)


def open_workspace(mode, local_dir=LOCAL_DIR, sample_dir=SAMPLE_DIR):
    db = Database(Path(local_dir) / f"{mode}.sqlite3")
    if mode == "demo":
        sample_dir = Path(sample_dir)
        manifests = db.frame("SELECT file_sha256 FROM ingestion_runs WHERE accepted > 0")
        imported = set(manifests["file_sha256"])
        for source in ADAPTERS:
            filename = trade_filename(source)
            payload = (sample_dir / filename).read_bytes()
            if hashlib.sha256(payload).hexdigest() not in imported:
                ingest_transactions(db, payload, source, filename)
        payload = (sample_dir / PRICE_FILE).read_bytes()
        if hashlib.sha256(payload).hexdigest() not in imported:
            ingest_prices(db, payload, PRICE_FILE)
        saved = set(db.frame("SELECT as_of FROM portfolio_snapshots")["as_of"])
        for day in SNAPSHOT_DATES:
            if day not in saved:
                save_snapshot(db, day, "synthetic_demo")
    return db
