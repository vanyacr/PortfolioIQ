"""SQLite schema, parameterized reads and transactional write boundaries."""

from contextlib import contextmanager
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool

SCHEMA = """
CREATE TABLE IF NOT EXISTS owners (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS securities (
    ticker TEXT PRIMARY KEY NOT NULL, company TEXT NOT NULL, sector TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS data_sources (
    code TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ingestion_runs (
    id INTEGER PRIMARY KEY,
    source TEXT REFERENCES data_sources(code),
    kind TEXT NOT NULL CHECK (kind IN ('transactions','prices')),
    filename TEXT NOT NULL, file_sha256 TEXT NOT NULL, ingested_at TEXT NOT NULL,
    processed INTEGER NOT NULL, accepted INTEGER NOT NULL,
    rejected INTEGER NOT NULL, duplicates INTEGER NOT NULL, missing_rows INTEGER NOT NULL,
    CHECK (processed = accepted + rejected + duplicates)
);
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY, transaction_id TEXT NOT NULL, external_id TEXT,
    identity_kind TEXT NOT NULL CHECK (identity_kind IN ('external','fingerprint')),
    source TEXT NOT NULL REFERENCES data_sources(code),
    owner_id INTEGER NOT NULL REFERENCES owners(id),
    ticker TEXT NOT NULL REFERENCES securities(ticker),
    transaction_type TEXT NOT NULL CHECK (transaction_type IN ('BUY','SELL')),
    quantity TEXT NOT NULL CHECK (CAST(quantity AS REAL) > 0),
    unit_price TEXT NOT NULL CHECK (CAST(unit_price AS REAL) > 0),
    currency TEXT NOT NULL CHECK (currency = 'INR'),
    transaction_date TEXT NOT NULL, ingested_at TEXT NOT NULL,
    run_id INTEGER NOT NULL REFERENCES ingestion_runs(id), source_row INTEGER NOT NULL,
    UNIQUE (source, identity_kind, transaction_id), UNIQUE (run_id, source_row)
);
CREATE INDEX IF NOT EXISTS transactions_history
    ON transactions(owner_id, source, ticker, transaction_date, id);
CREATE INDEX IF NOT EXISTS transactions_date ON transactions(transaction_date);
CREATE TABLE IF NOT EXISTS validation_errors (
    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES ingestion_runs(id),
    source_row INTEGER NOT NULL,
    disposition TEXT NOT NULL CHECK (disposition IN ('rejected','duplicate')),
    code TEXT NOT NULL, message TEXT NOT NULL, raw_json TEXT NOT NULL,
    UNIQUE (run_id, source_row)
);
CREATE TABLE IF NOT EXISTS missing_field_counts (
    run_id INTEGER NOT NULL REFERENCES ingestion_runs(id),
    field TEXT NOT NULL, missing_count INTEGER NOT NULL CHECK (missing_count > 0),
    PRIMARY KEY (run_id, field)
);
CREATE TABLE IF NOT EXISTS reference_prices (
    ticker TEXT NOT NULL REFERENCES securities(ticker), price_date TEXT NOT NULL,
    close_price TEXT NOT NULL CHECK (CAST(close_price AS REAL) > 0),
    currency TEXT NOT NULL CHECK (currency = 'INR'),
    run_id INTEGER NOT NULL REFERENCES ingestion_runs(id), source_row INTEGER NOT NULL,
    PRIMARY KEY (ticker, price_date), UNIQUE (run_id, source_row)
);
CREATE TABLE IF NOT EXISTS portfolio_snapshots (
    as_of TEXT PRIMARY KEY NOT NULL, origin TEXT NOT NULL, created_at TEXT NOT NULL,
    cost_basis REAL NOT NULL, market_value REAL, realized_pl REAL NOT NULL,
    unrealized_pl REAL, open_positions INTEGER NOT NULL, priced_positions INTEGER NOT NULL,
    transaction_count INTEGER NOT NULL,
    transaction_watermark INTEGER NOT NULL REFERENCES ingestion_runs(id),
    price_watermark INTEGER REFERENCES ingestion_runs(id)
);
"""

TRANSACTION_QUERY = """
SELECT t.id AS ledger_id, t.transaction_id, t.external_id, t.identity_kind,
       t.source, o.name AS owner, t.ticker, s.company, s.sector,
       t.transaction_type, t.quantity, t.unit_price, t.currency,
       t.transaction_date, t.ingested_at, t.run_id, t.source_row,
       r.filename, r.file_sha256
FROM transactions t
JOIN owners o ON o.id = t.owner_id
JOIN securities s ON s.ticker = t.ticker
JOIN ingestion_runs r ON r.id = t.run_id
ORDER BY t.transaction_date, t.id
"""

LATEST_PRICES_QUERY = """
WITH ranked AS (
    SELECT p.*, r.filename, r.file_sha256,
           ROW_NUMBER() OVER (PARTITION BY p.ticker ORDER BY p.price_date DESC) AS rank
    FROM reference_prices p JOIN ingestion_runs r ON r.id = p.run_id
    WHERE p.price_date <= ?
)
SELECT ticker, price_date, close_price, currency, run_id, source_row, filename, file_sha256
FROM ranked WHERE rank = 1 ORDER BY ticker
"""


class Database:
    def __init__(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(URL.create("sqlite", database=str(path)), poolclass=NullPool)

        @event.listens_for(self.engine, "connect")
        def enable_constraints(connection, _record):
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 10000")

        with self.write() as connection:
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    connection.exec_driver_sql(statement)

    @contextmanager
    def write(self):
        with self.engine.connect() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            try:
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

    @contextmanager
    def read(self):
        with self.engine.connect() as connection:
            connection.exec_driver_sql("BEGIN")
            yield connection

    def frame(self, query, parameters=()):
        with self.read() as connection:
            return read_frame(connection, query, parameters)


def read_frame(connection, query, parameters=()):
    result = connection.exec_driver_sql(query, parameters)
    return pd.DataFrame(result.fetchall(), columns=list(result.keys()))
