import asyncio
import csv
import io
import time
from datetime import date
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest

from apps.api.app.analytics import AccountingError, history, require_chronology, summarize
from apps.api.app.ingestion import inspect, parse_trades
from apps.api.app.main import RequestSafety, app, csv_response
from apps.api.app.security import Settings


def test_quoted_csv_headers_and_indian_data():
    sample = (
        b'"owner","ticker","company","sector","side","qty","price","fees","currency","date"\n'
        b'A,TCS,TCS,Technology,BUY,1.5,"1,23,456.12345678",2.50,INR,2-1-2025\n'
    )
    spec = inspect(sample)
    assert spec["adapter"] == "generic" and spec["delimiter"] == ","
    assert spec["mapping"]["unit_price"] == "price"
    _, processed, accepted, findings = parse_trades(
        sample, uuid4(), {"number_format": "indian", "date_format": "%d-%m-%Y"}
    )
    assert processed == 1 and not findings
    assert accepted[0]["unit_price"] == Decimal("123456.12345678")
    assert accepted[0]["transaction_date"] == date(2025, 1, 2)


@pytest.mark.parametrize("value", ["=text", " +text", "\ufeff=leading", "＋fullwidth", "\ttext", " ＠text"])
def test_csv_text_cells_are_escaped_but_numeric_losses_remain_numeric(value):
    output = csv_response("owners", [{"owner": value, "realized_pl": Decimal("-2.50")}], date(2025, 1, 2))
    row = next(csv.DictReader(io.StringIO(output.body.decode("utf-8-sig"))))
    assert row["owner"] == "'" + value
    assert row["realized_pl"] == "-2.50"
    assert output.headers["content-disposition"].startswith("attachment;")


def test_export_dates_and_cors_match_api():
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            for query in ("as_of=9999-01-01", "start=2025-01-02&as_of=2025-01-01"):
                assert (await client.get("/demo/reports/summary?" + query)).status_code == 422
                assert (await client.get("/demo?" + query)).status_code == 422
            options = {"Access-Control-Request-Method": "POST"}
            future = await client.options("/imports/preview", headers={**options, "Origin": "https://unrelated.example"})
            assert future.status_code == 400 and "Access-Control-Allow-Origin" not in future.headers
            allowed = await client.options("/imports/preview", headers={**options, "Origin": "http://localhost:3000"})
            assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
            response = await client.get("/demo/reports/summary")
            assert response.headers["cache-control"] == "no-store"
            assert response.headers["x-content-type-options"] == "nosniff"
    asyncio.run(run())


def test_ingress_budget_is_independent_of_caller_supplied_credentials():
    limited = RequestSafety(app)
    limited.counters["127.0.0.1"] = (int(time.monotonic()) // 60, 240)

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=limited), base_url="http://test") as client:
            response = await client.get("/demo", headers={"Authorization": "Bearer unverified"})
            assert response.status_code == 429 and response.headers["retry-after"] == "60"
    asyncio.run(run())


def test_production_fails_closed_on_broad_origins_or_unverified_database_tls():
    args = {"supabase_url": "https://auth.example", "supabase_publishable_key": "sample-public",
            "supabase_service_role_key": "sample-administrative",
            "database_url": "postgresql://restricted@db.example/postgres?sslmode=verify-full",
            "cors_origins": "https://site.example"}
    Settings(**args).require_production_settings()
    with pytest.raises(ValueError, match="HTTPS"):
        Settings(**{**args, "cors_origins": "*"}).require_production_settings()
    with pytest.raises(ValueError, match="sslmode=verify-full"):
        Settings(**{**args, "database_url": args["database_url"].replace("verify-full", "require")}).require_production_settings()


def test_fractional_purchases_partial_sale_and_complete_sale_with_fees():
    """Manual worksheet: 3 shares at an effective total cost of 55.50, average 18.50."""
    portfolio = uuid4()
    base = {"owner": "Owner A", "source": "Manual", "ticker": "TEST", "company": "Example Co.",
            "sector": "Technology", "portfolio_id": portfolio, "portfolio_name": "First"}

    def row(sequence, day, side, quantity, price, fees):
        return {**base, "transaction_date": day, "sequence": sequence, "transaction_type": side,
                "quantity": Decimal(quantity), "unit_price": Decimal(price), "fees": Decimal(fees)}

    first, partial, final = date(2025, 1, 1), date(2025, 1, 4), date(2025, 1, 10)
    buys = [row(1, first, "BUY", "1.25", "16", "0.50"), row(2, first, "BUY", "1.75", "19.5", "0.875")]
    sales = [row(3, partial, "SELL", ".5", "22", ".25"), row(4, final, "SELL", "2.5", "17.50", ".50")]
    ledger = [*sales, *buys]
    require_chronology(ledger)
    prices = [{"ticker": "TEST", "price_date": partial, "close_price": Decimal("20")},
              {"ticker": "TEST", "price_date": final, "close_price": Decimal("999")}]
    interim = summarize(ledger, prices, partial)
    assert interim["holdings"][0]["average_cost"] == Decimal("18.50000000")
    assert interim["metrics"]["cost_basis"] == Decimal("46.25")
    assert interim["metrics"]["gross_purchases"] == Decimal("54.125")
    assert interim["metrics"]["realized_pl"] == Decimal("1.50")
    assert interim["metrics"]["market_value"] == Decimal("50")
    assert interim["owners"][0]["unrealized_pl"] == Decimal("3.75")
    settled = summarize(ledger, prices, final, start=partial)
    assert settled["holdings"] == []
    assert settled["metrics"]["gross_purchases"] == Decimal(0)
    assert settled["metrics"]["cost_basis"] == Decimal(0)
    assert settled["metrics"]["realized_pl"] == Decimal("-1.50")
    assert history(ledger, prices, final)[0]["market_value"] is None
    with pytest.raises(AccountingError):
        require_chronology([row(0, first, "SELL", ".5", "22", ".25"), *buys])


def test_stale_and_missing_prices_across_portfolios_and_owners():
    day, today = date(2025, 1, 1), date(2025, 1, 10)
    first, second = uuid4(), uuid4()
    base = {"source": "Manual", "transaction_date": day, "transaction_type": "BUY", "fees": Decimal(0),
            "quantity": Decimal(2), "unit_price": Decimal("4.25"), "sector": "Technology"}
    ledger = [
        {**base, "owner": "A", "ticker": "TEST", "company": "Example", "sequence": 1,
         "portfolio_id": first, "portfolio_name": "First"},
        {**base, "owner": "B", "ticker": "OTHER", "company": "Other", "sequence": 2,
         "portfolio_id": second, "portfolio_name": "Second"},
    ]
    result = summarize(ledger, [{"ticker": "TEST", "price_date": day, "close_price": Decimal("5")}], today,
                       portfolio_count=2)
    assert result["metrics"]["cost_basis"] == Decimal("17.00")
    assert result["metrics"]["market_value"] is None
    assert result["metrics"]["stale_count"] == 1
    assert result["metrics"]["portfolio_count"] == 2
    assert result["owners"][0]["market_value"] == Decimal(10)
    assert result["owners"][1]["market_value"] is None
    assert {row["name"]: row["cost_basis"] for row in result["allocations"]["portfolio_name"]} == {
        "First": Decimal("8.50"), "Second": Decimal("8.50"),
    }
