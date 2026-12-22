import csv
import io
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import pytest
from sqlalchemy.exc import IntegrityError

from src.analytics import (
    SNAPSHOT_QUERY, allocation, filter_ledger, history, owner_breakdown, save_snapshot, value_portfolio,
)
from src.database import Database, LATEST_PRICES_QUERY, TRANSACTION_QUERY
from src.demo import generate_samples, open_workspace, SAMPLE_DIR
from src.ingestion.pipeline import ingest_prices, ingest_transactions
from src.reporting import FINDINGS_QUERY, MISSING_FIELDS_QUERY, RUN_QUERY, export_csv, quality_report
from src.validation import InputError, MAX_BYTES

CEDAR = "trade_id,account_holder,symbol,issuer,industry,side,shares,trade_price,ccy,trade_date"
EARLY = "2024-01-01"
END = "2024-12-31"


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "test.sqlite3")


def csv_bytes(header, *rows, delimiter=","):
    return ("\n".join([header, *rows]) + "\n").encode()


def trade(ref, *, owner="A", ticker="TCS", side="B", qty=10, price=100, day=EARLY, currency="INR"):
    return f"{ref},{owner},{ticker},Company,Technology,{side},{qty},{price},{currency},{day}"


def load(db, *rows):
    return ingest_transactions(db, csv_bytes(CEDAR, *rows), "cedar", "broker.csv")


@pytest.mark.parametrize(("source", "header", "row", "delimiter"), [
    ("cedar", "Trade ID,Account Holder,Symbol,Issuer,Industry,Side,Shares,Trade Price,CCY,Trade Date",
     'a,A,tcs.ns,Company,Technology,B,2,"1,234.50",INR,2024-02-13', ","),
    ("harbor", "Execution Ref;Client;Instrument;Security Name;Sector Group;Action;Units Filled;Execution Rate;Settle Currency;Execution Day",
     "a;A;NSE:TCS;Company;Technology;Purchase;2;1.234,50;INR;13/02/2024", ";"),
    ("meridian", "Deal Number,Portfolio,Scrip Code,Scrip Description,Market Bucket,Direction,Filled Qty,Net Rate,Denomination,Booked On",
     "a,A,tcs-eq,Company,Technology,Long,2,1 234.50,INR,13-Feb-2024", ","),
    ("quartz", "Order Line|Beneficiary|Asset|Listed Entity|Classification|Movement|Lots|Price Paise|ISO|Value Dt",
     "a|A| tcs |Company|Technology|IN|2|123_450|INR|20240213", "|"),
])
def test_adapters_map_real_formats(db, source, header, row, delimiter):
    result = ingest_transactions(db, csv_bytes(header, row, delimiter=delimiter), source, "test.csv")
    assert result["accepted"] == 1
    ledger = db.frame(TRANSACTION_QUERY).iloc[0]
    assert (ledger["ticker"], ledger["transaction_date"], ledger["owner"]) == ("TCS", "2024-02-13", "A")
    assert (float(ledger["quantity"]), float(ledger["unit_price"])) == (2.0, 1234.5)
    assert (ledger["transaction_type"], ledger["currency"], ledger["external_id"]) == ("BUY", "INR", "a")
    assert ledger["run_id"] == result["run_id"]
    assert ledger["source_row"] == 2
    assert len(ledger["file_sha256"]) == 64


def test_quarantine_and_missing_field_counts(db):
    result = load(db, trade("ok"), trade("missing", owner="", qty=""), trade("qty", qty=-1),
                  trade("date", day="2024-02-30"), trade("ccy", currency="USD"),
                  trade("sell", side="S", qty=11), "broken,columns")
    assert (result["processed"], result["accepted"], result["rejected"]) == (7, 1, 6)
    findings = db.frame(FINDINGS_QUERY)
    assert set(findings["code"]) == {
        "missing_required", "invalid_number", "invalid_date", "unsupported_currency", "oversell", "row_width",
    }
    assert findings["raw_json"].str.len().min() > 0
    assert result["missing_rows"] == 2
    assert {"owner", "quantity"} <= set(db.frame(MISSING_FIELDS_QUERY)["field"])
    report = quality_report(db.frame(RUN_QUERY)).iloc[0]
    assert report["completeness_pct"] == pytest.approx(100 * 5 / 7)
    assert report["quality_score_pct"] == pytest.approx(100 / 7)


@pytest.mark.parametrize("payload", [
    b"", b"x" * (MAX_BYTES + 1), b"bad,header\n1,2", b"\xff\x00",
    (CEDAR + '\n"unterminated').encode(),
    (CEDAR + ",TRADE ID\nx").encode(),
])
def test_structurally_invalid_files_do_not_mutate(db, payload):
    with pytest.raises(InputError):
        ingest_transactions(db, payload, "cedar", "bad.csv")
    assert db.frame(RUN_QUERY).empty


def test_identity_prevents_reimports_and_preserves_distinct_fills(db):
    identical = [trade("one"), trade("two"), trade("one"), trade(""), trade("")]
    first = load(db, *identical)
    assert (first["accepted"], first["duplicates"]) == (3, 2)
    second = load(db, *reversed(identical))
    assert (second["accepted"], second["duplicates"]) == (0, 5)
    conflict = load(db, trade("one", qty=99))
    assert conflict["rejected"] == 1
    assert set(db.frame(FINDINGS_QUERY)["code"]) == {"duplicate", "identity_conflict"}
    assert len(db.frame(TRANSACTION_QUERY)) == 3


def test_duplicate_imports_are_safe_across_threads(db):
    with ThreadPoolExecutor(max_workers=2) as pool:
        runs = list(pool.map(lambda _: load(db, trade("shared")), range(2)))
    assert sorted(run["accepted"] for run in runs) == [0, 1]
    assert len(db.frame(TRANSACTION_QUERY)) == 1


def test_chronology_protects_later_positions(db):
    original = load(db, trade("later-sell", side="S", qty=10, day="2024-04-01"),
                    trade("first-buy"), trade("later-buy", day="2024-05-01"))
    assert original["accepted"] == 3
    rejected = load(db, trade("backdated-sell", side="S", qty=1, day="2024-02-01"))
    assert rejected["rejected"] == 1
    assert db.frame(FINDINGS_QUERY).iloc[0]["code"] == "oversell"


def test_cost_basis_sells_and_owner_aggregation(db):
    load(db, trade("buy1"), trade("buy2", price=200, day="2024-02-01"),
         trade("sell", side="S", qty=5, price=220, day="2024-03-01"), trade("other", owner="B", qty=4))
    prices = b"ticker,price_date,close_price,currency\nTCS,2024-03-05,190,INR\n"
    ingest_prices(db, prices, "prices.csv")
    valuation = value_portfolio(db.frame(TRANSACTION_QUERY), db.frame(LATEST_PRICES_QUERY, (END,)),
                                END, "2024-02-01")
    owners = owner_breakdown(valuation).set_index("owner")
    first = valuation.holdings[valuation.holdings["owner"] == "A"].iloc[0]
    assert first["average_cost"] == 150
    assert first["quantity"] == 15
    assert first["cost_basis"] == 2250
    assert owners.at["A", "realized_pl"] == 350
    assert owners.at["A", "market_value"] == 2850
    assert owners.at["A", "unrealized_pl"] == 600
    assert owners.at["B", "cost_basis"] == 400
    assert valuation.metrics["gross_purchases"] == 2000
    assert valuation.metrics["concentration_hhi"] == 1
    assert allocation(valuation, "ticker").iloc[0]["allocation_pct"] == 100
    assert set(filter_ledger(db.frame(TRANSACTION_QUERY), owners=["B"])["owner"]) == {"B"}


def test_closed_position_preserves_realized_profit(db):
    load(db, trade("b"), trade("s", side="S", price=131, day="2024-02-01"))
    result = value_portfolio(db.frame(TRANSACTION_QUERY), db.frame(LATEST_PRICES_QUERY, (END,)), END)
    assert result.holdings.empty
    assert result.metrics["realized_pl"] == 310
    assert result.metrics["market_value"] == 0
    assert owner_breakdown(result).iloc[0]["market_value"] == 0


def test_missing_prices_and_as_of_snapshot_no_lookahead(db):
    load(db, trade("early"), trade("late", ticker="INFY", day="2024-04-01"))
    payload = b"ticker,price_date,close_price,currency\nTCS,2024-02-01,150,INR\nTCS,2024-11-01,225,INR\n"
    assert ingest_prices(db, payload, "prices.csv")["accepted"] == 2
    assert ingest_prices(db, payload, "prices.csv")["duplicates"] == 2
    as_of = "2024-03-01"
    assert save_snapshot(db, as_of, "user_created")
    assert not save_snapshot(db, as_of, "user_created")
    assert save_snapshot(db, END, "user_created")
    snapshots = db.frame(SNAPSHOT_QUERY)
    assert snapshots["transaction_count"].tolist() == [1, 2]
    assert snapshots.iloc[0]["market_value"] == 1500
    assert pd.isna(snapshots.iloc[1]["market_value"])
    assert pd.isna(snapshots.iloc[1]["unrealized_pl"])
    timeline = history(db.frame(TRANSACTION_QUERY), db.frame("SELECT * FROM reference_prices"), [EARLY, as_of, END])
    assert pd.isna(timeline.iloc[0]["market_value"])
    assert timeline.iloc[1]["market_value"] == 1500
    assert timeline.iloc[2]["priced_positions"] == 1


def test_price_validation_preserves_accepted_close(db):
    load(db, trade("one"))
    result = ingest_prices(db, (
        b"ticker,price_date,close_price,currency\n"
        b"TCS,2024-04-01,150,INR\nTCS,2024-04-01,151,INR\n"
        b"UNKNOWN,2024-04-01,152,INR\nTCS,2024-04-02,150,USD\n"
    ), "prices.csv")
    assert (result["accepted"], result["rejected"]) == (1, 3)
    assert set(db.frame(FINDINGS_QUERY)["code"]) == {"price_conflict", "unknown_ticker", "unsupported_currency"}
    price = db.frame(LATEST_PRICES_QUERY, (END,)).iloc[0]
    assert price["close_price"] == "150"
    assert price["source_row"] == 2


def test_multiline_csv_record_retains_physical_lineage(db):
    load(db, 'multi,"Owner\nName",TCS,Company,Technology,B,1,100,INR,2024-01-01')
    recorded = db.frame(TRANSACTION_QUERY).iloc[0]
    assert recorded["owner"] == "Owner Name"
    assert recorded["source_row"] == 3


def test_database_persistence_foreign_keys_and_rollback(db, tmp_path):
    load(db, trade("persist"))
    reopened = Database(tmp_path / "test.sqlite3")
    assert reopened.frame(TRANSACTION_QUERY)["external_id"].tolist() == ["persist"]
    with pytest.raises(IntegrityError):
        with reopened.write() as connection:
            connection.exec_driver_sql("INSERT INTO owners(name) VALUES (?)", ("Rollback",))
            connection.exec_driver_sql("INSERT INTO missing_field_counts VALUES (99999, 'owner', 1)")
    assert reopened.frame("SELECT name FROM owners")["name"].tolist() == ["A"]


def test_export_roundtrip_schema_and_formula_escaping(db):
    load(db, trade("export", owner="=1+1"))
    ledger = db.frame(TRANSACTION_QUERY)
    rows = list(csv.DictReader(io.StringIO(export_csv(ledger).decode("utf-8-sig"))))
    assert list(rows[0]) == list(ledger.columns)
    assert rows[0]["owner"] == "'=1+1"
    assert rows[0]["external_id"] == "export"
    assert rows[0]["source_row"] == "2"
    assert export_csv(ledger.iloc[:0]).decode("utf-8-sig").splitlines() == [",".join(ledger.columns)]


def test_bundled_demo_is_reproducible_and_workspace_isolated(tmp_path):
    generated = tmp_path / "samples"
    generate_samples(generated)
    for sample in generated.iterdir():
        assert sample.read_bytes() == (SAMPLE_DIR / sample.name).read_bytes()
    demo = open_workspace("demo", tmp_path, generated)
    local = open_workspace("local", tmp_path, generated)
    assert len(demo.frame(TRANSACTION_QUERY)) == 208
    assert len(demo.frame(SNAPSHOT_QUERY)) == 8
    assert local.frame(TRANSACTION_QUERY).empty
    assert local.frame("SELECT * FROM reference_prices").empty
    again = open_workspace("demo", tmp_path, generated)
    assert len(again.frame(RUN_QUERY)) == 5
