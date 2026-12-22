import asyncio
import csv
import io
import os
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from apps.api.app import security
from apps.api.app.analytics import AccountingError, history, require_chronology, summarize
from apps.api.app.database import consume_request_budget, database
from apps.api.app.ingestion import checked_batch, inspect, parse_trades
from apps.api.app.main import app
from src.validation import InputError

ROOT = Path(__file__).resolve().parents[3]
EARLY = date(2025, 1, 1)
LATER = date(2025, 2, 1)


def request(method, path, **kwargs):
    async def send():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, path, **kwargs)
    return asyncio.run(send())


def generic_row(ref="a", side="BUY", qty="10", price="100", fees="0", day="2025-01-01", ticker="TEST"):
    return f"{ref},Main account,{ticker},Example Company,Technology,{side},{qty},{price},{fees},INR,{day}"


def generic(*rows):
    header = "external_id,owner,ticker,company,sector,transaction_type,quantity,unit_price,fees,currency,transaction_date"
    return "\n".join((header, *rows)).encode()


def sample_trade(**values):
    return {"owner": "A", "source": "Manual", "ticker": "TEST", "company": "Example Company",
            "sector": "Technology", "portfolio_id": uuid4(), "portfolio_name": "Main",
            "transaction_type": "BUY", "quantity": Decimal(10), "unit_price": Decimal(100),
            "fees": Decimal(20), "transaction_date": EARLY, "sequence": 1, **values}


@pytest.mark.parametrize(("code", "expected"), [("cedar", 51), ("harbor", 53), ("meridian", 54), ("quartz", 50)])
def test_all_sample_adapters(code, expected):
    payload = (ROOT / "data" / "samples" / f"synthetic_{code}_trades.csv").read_bytes()
    assert inspect(payload)["adapter"] == code
    _, count, candidates, findings = parse_trades(payload, uuid4(), {})
    accepted, findings = checked_batch(candidates, findings, [], {})
    assert (len(accepted), count) == (expected, expected + 6)
    assert {row["code"] for row in findings} == {
        "duplicate", "oversell", "missing_required", "invalid_number", "invalid_date", "unsupported_currency",
    }


def test_mapping_strict_input_and_distinct_external_ids():
    csv_text = ("ref;who;stock;business;industry;direction;units;rate;charge;iso;when\n"
                "A;Family;NSE:INFY;Infosys;Tech;buy;2;1.234,56;1,25;INR;16/03/2025\n"
                "B;Family;NSE:INFY;Infosys;Tech;buy;2;1.234,56;1,25;INR;16/03/2025\n"
                "A;Family;NSE:INFY;Infosys;Tech;buy;2;1.234,56;1,25;INR;16/03/2025")
    mapping = dict(zip(
        ("external_id", "owner", "ticker", "company", "sector", "transaction_type", "quantity",
         "unit_price", "fees", "currency", "transaction_date"),
        csv_text.splitlines()[0].split(";"), strict=True,
    ))
    options = {"mapping": mapping, "date_format": "%d/%m/%Y", "number_format": "comma", "delimiter": ";"}
    payload = csv_text.encode()
    assert inspect(payload)["adapter"] == "generic"
    _, _, candidates, findings = parse_trades(payload, uuid4(), options)
    accepted, findings = checked_batch(candidates, findings, [], {})
    assert [row["external_id"] for row in accepted] == ["A", "B"]
    assert accepted[0]["unit_price"] == Decimal("1234.56")
    assert accepted[0]["fees"] == Decimal("1.25")
    assert accepted[0]["ticker"] == "INFY"
    assert findings[0]["disposition"] == "duplicate"
    with pytest.raises(InputError):
        parse_trades(b'owner,broken\n"unclosed', uuid4(), {})


def test_fees_partial_sell_and_no_future_prices():
    buy = sample_trade()
    sell = {**buy, "transaction_type": "SELL", "sequence": 2, "quantity": Decimal(5),
            "unit_price": Decimal(150), "fees": Decimal(5), "transaction_date": LATER}
    prices = [{"ticker": "TEST", "price_date": LATER, "close_price": Decimal(120)}]
    results = summarize([sell, buy], prices, LATER)
    assert results["metrics"]["gross_purchases"] == 1000
    assert results["metrics"]["cost_basis"] == 510
    assert results["metrics"]["realized_pl"] == 235
    assert results["metrics"]["unrealized_pl"] == 90
    assert results["holdings"][0]["average_cost"] == 102
    assert history([sell, buy], prices, LATER)[0]["market_value"] is None
    with pytest.raises(AccountingError):
        require_chronology([{**sell, "transaction_date": date(2024, 12, 31)}, buy])


def test_public_routes_and_immutable_demo():
    result = request("GET", "/demo")
    assert result.status_code == 200
    base = result.json()
    assert base["demo"] is True and base["metrics"]["holdings_count"] == 77
    practice = request("GET", "/demo?practice=cedar").json()
    assert practice["metrics"]["holdings_count"] > base["metrics"]["holdings_count"]
    assert request("GET", "/demo").json()["metrics"] == base["metrics"]
    portfolio_id = base["portfolios"][0]["id"]
    selected = request("GET", f"/demo?portfolio_id={portfolio_id}").json()
    assert selected["metrics"]["portfolio_count"] == 1
    for report in ("holdings", "transactions", "summary", "owners", "quality", "snapshots", "rejected"):
        response = request("GET", f"/demo/reports/{report}")
        assert response.status_code == 200
        assert "synthetic" in response.headers["content-disposition"]
        assert response.headers["cache-control"] == "no-store"
        rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
        assert len(rows) > 0 and rows[0]["report_currency"] == "INR"
    assert request("GET", "/workspace").status_code == 401
    assert request("POST", "/portfolios", json={"name": "Private"}).status_code == 401
    assert request("POST", "/imports/inspect", content=b"x" * (6 * 1024 * 1024 + 1)).status_code == 413


@pytest.fixture
def signing(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setenv("SUPABASE_URL", "https://issuer.example")
    security.settings.cache_clear()
    monkeypatch.setattr(security, "jwks", lambda _issuer: SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=key.public_key(), algorithm_name="RS256")))

    def token(user_id, **claims):
        payload = {"sub": str(user_id), "iss": "https://issuer.example/auth/v1", "aud": "authenticated",
                   "role": "authenticated", "exp": datetime.now(UTC) + timedelta(minutes=5), **claims}
        return {"Authorization": "Bearer " + jwt.encode(payload, key, algorithm="RS256", headers={"kid": "test"})}

    yield token
    security.settings.cache_clear()


def test_issuer_audience_expiry_and_role_are_enforced(signing):
    user = uuid4()
    for fields in ({"iss": "https://wrong.example/auth/v1"}, {"aud": "other"},
                   {"exp": datetime.now(UTC) - timedelta(seconds=1)}, {"role": "anon"}, {"is_anonymous": True}):
        assert request("GET", "/workspace", headers=signing(user, **fields)).status_code == 401
    valid = signing(user)
    token = valid["Authorization"]
    # Change a signature character guaranteed to alter decoded bytes.
    header, payload, signature = token.split(".")
    invalid = f"{header}.{payload}.{'A' if signature[0] != 'A' else 'B'}{signature[1:]}"
    assert request("GET", "/workspace", headers={"Authorization": invalid}).status_code == 401


@pytest.fixture(scope="module")
def postgres_users():
    admin_url = os.environ.get("TEST_DATABASE_ADMIN_URL")
    if not admin_url:
        pytest.skip("Set TEST_DATABASE_ADMIN_URL to a fresh isolated PostgreSQL database named portfolioiq_test.")
    connection = psycopg.conninfo.conninfo_to_dict(admin_url)
    assert connection.get("host") in ("localhost", "127.0.0.1", "::1")
    user_a, user_b = uuid4(), uuid4()
    with psycopg.connect(admin_url, autocommit=True) as conn:
        assert conn.execute("SELECT current_database()").fetchone()[0] == "portfolioiq_test"
        conn.execute("CREATE SCHEMA IF NOT EXISTS auth")
        conn.execute("CREATE TABLE IF NOT EXISTS auth.users (id uuid PRIMARY KEY)")
        conn.execute("""
            DO $$ BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN CREATE ROLE anon NOLOGIN; END IF;
              IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN CREATE ROLE authenticated NOLOGIN; END IF;
            END $$;
        """)
        if conn.execute("SELECT to_regclass('public.portfolios')").fetchone()[0] is None:
            conn.execute((ROOT / "supabase" / "migrations" / "202612100001_portfolioiq.sql").read_text(encoding="utf8"))
        if conn.execute("SELECT to_regclass('public.request_budgets')").fetchone()[0] is None:
            conn.execute((ROOT / "supabase" / "migrations" / "202612110001_request_budgets.sql").read_text(encoding="utf8"))
        role = conn.execute("SELECT rolname FROM pg_roles WHERE rolname='portfolioiq_test_login'").fetchone()
        if not role:
            conn.execute("CREATE ROLE portfolioiq_test_login LOGIN NOINHERIT NOBYPASSRLS")
            conn.execute("GRANT portfolioiq_api TO portfolioiq_test_login")
        conn.execute("INSERT INTO auth.users VALUES (%s),(%s)", (user_a, user_b))
    runtime_url = psycopg.conninfo.make_conninfo(admin_url, user="portfolioiq_test_login")
    return user_a, user_b, runtime_url


def test_transactional_import_rls_and_safe_history(postgres_users, signing, monkeypatch):
    user_a, user_b, runtime_url = postgres_users
    monkeypatch.setenv("DATABASE_URL", runtime_url)
    security.settings.cache_clear()

    alice, bob = signing(user_a), signing(user_b)
    a = request("POST", "/onboarding", headers=alice, json={"display_name": "Alice", "portfolio": {"name": "Personal A"}})
    assert a.status_code == 200, a.text
    p1 = a.json()["portfolio"]["id"]
    b = request("POST", "/portfolios", headers=bob, json={"name": "Family B"})
    assert b.status_code == 201, b.text
    p2 = b.json()["id"]

    def batch(mode, csv_payload, target=p1, headers=None):
        return request("POST", f"/imports/{mode}", headers=headers or alice, files={"file": ("broker.csv", csv_payload)},
                       data={"portfolio_id": target, "options": "{}"})

    payload = generic(generic_row("first", fees="10"), generic_row("second", fees="10"), generic_row("bad", qty="-1"))
    preview = batch("preview", payload)
    assert preview.status_code == 200 and preview.json()["accepted"] == 2, preview.text
    assert not request("GET", "/transactions", headers=alice).json()["rows"]
    saved = batch("commit", payload)
    assert saved.status_code == 200 and saved.json()["accepted"] == 2, saved.text
    assert batch("commit", payload).json()["duplicates"] == 2
    assert batch("commit", payload, headers=bob).status_code == 404
    assert batch("commit", payload, target=p2, headers=alice).status_code == 404
    sales = generic(generic_row("sell", "SELL", "3", "130", "2", "2025-02-01"))
    assert batch("commit", sales).json()["accepted"] == 1
    assert request("POST", f"/imports/{saved.json()['run_id']}/reverse", headers=alice).status_code == 409
    assert request("POST", f"/imports/{saved.json()['run_id']}/reverse", headers=bob).status_code == 404
    assert batch("commit", generic(generic_row("oversell", "SELL", "30", "100", "0", "2025-01-15"))).json()["rejected"] == 1
    assert request("POST", "/prices", headers=alice, json={"ticker": "TEST", "close_price": "150", "price_date": "2025-02-02"}).status_code == 200
    missing = request("GET", f"/workspace?portfolio_id={p1}&as_of=2025-02-01", headers=alice)
    assert missing.status_code == 200, missing.text
    assert missing.json()["metrics"]["market_value"] is None
    actual = request("GET", f"/workspace?portfolio_id={p1}&as_of=2025-02-02", headers=alice).json()
    assert Decimal(actual["metrics"]["market_value"]) == 2550
    for created in (True, False):
        snap = request("POST", "/snapshots", headers=alice, json={"portfolio_id": p1, "as_of": "2025-02-02"})
        assert snap.json() == {"created": created}
    assert request("GET", f"/workspace?portfolio_id={p1}", headers=bob).status_code == 404
    assert request("GET", f"/reports/transactions?portfolio_id={p1}", headers=bob).status_code == 404
    assert "TEST" not in request("GET", "/reports/transactions", headers=bob).text
    assert request("PATCH", f"/portfolios/{p1}", json={"name": "Cross-user"}, headers=bob).status_code == 404
    transaction = request("GET", "/transactions", headers=alice).json()["rows"][0]["id"]
    assert request("DELETE", f"/transactions/{transaction}", headers=bob).status_code == 404
    assert request("PATCH", f"/transactions/{transaction}", headers=bob, json={
        "owner":"Main", "ticker":"TEST", "company":"Example Company", "sector":"Technology",
        "transaction_type":"BUY", "quantity":"1", "unit_price":"1", "transaction_date":"2025-01-01",
    }).status_code == 404
    with database(user_b) as conn:
        assert conn.execute("SELECT id FROM transactions WHERE id=%s", (transaction,)).fetchone() is None
        assert conn.execute("DELETE FROM transactions WHERE id=%s", (transaction,)).rowcount == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
            conn.execute("UPDATE portfolios SET user_id=%s WHERE id=%s", (user_a, p2))
        with pytest.raises(psycopg.errors.ForeignKeyViolation), conn.transaction():
            conn.execute("INSERT INTO portfolio_owners(user_id,portfolio_id,name) VALUES (%s,%s,'Cross user')", (user_b, p1))
    security.settings.cache_clear()


def test_manual_edits_price_csv_and_account_fk_cascade(postgres_users, signing, monkeypatch):
    _, user, runtime_url = postgres_users
    monkeypatch.setenv("DATABASE_URL", runtime_url)
    security.settings.cache_clear()
    headers = signing(user)
    portfolio = request("POST", "/portfolios", headers=headers, json={"name": "Manual tests"}).json()["id"]
    trade = {
        "owner": "Manual owner", "source": "Entry", "ticker": "EXM", "company": "Example Co", "sector": "Energy",
        "transaction_type": "BUY", "quantity": "2", "unit_price": "25", "fees": "1", "transaction_date": "2025-02-01",
    }
    response = request("POST", "/transactions", headers=headers, json={**trade, "portfolio_id": portfolio})
    assert response.status_code == 201, response.text
    trade_id = response.json()["id"]
    response = request("PATCH", f"/transactions/{trade_id}", headers=headers, json={**trade, "quantity": "3"})
    assert response.status_code == 200
    response = request("POST", "/prices/import", headers=headers, files={
        "file": ("prices.csv", b"ticker,price_date,close_price,currency\nEXM,2025-02-02,35,INR\n"
                 b"EXM,2025-02-02,35,INR\nUNKNOWN,2025-02-02,1,INR")
    })
    assert response.status_code == 200
    assert {key: response.json()[key] for key in ("accepted", "duplicates", "rejected")} == {
        "accepted": 1, "duplicates": 1, "rejected": 1,
    }
    workspace = request("GET", f"/workspace?portfolio_id={portfolio}&as_of=2025-02-02", headers=headers).json()
    assert Decimal(workspace["metrics"]["market_value"]) == 105
    assert request("DELETE", f"/transactions/{trade_id}", headers=headers).json() == {"deleted": True}
    assert request("GET", f"/transactions?portfolio_id={portfolio}", headers=headers).json()["rows"] == []
    assert request("POST", "/transactions", headers=headers, json={**trade, "portfolio_id": portfolio}).status_code == 201
    with psycopg.connect(os.environ["TEST_DATABASE_ADMIN_URL"]) as conn:
        conn.execute("DELETE FROM auth.users WHERE id=%s", (user,))
    with database(user) as conn:
        for table in ("portfolios", "portfolio_owners", "transactions", "reference_prices", "audit_events", "request_budgets"):
            assert conn.execute(f"SELECT count(*) AS total FROM {table}").fetchone()["total"] == 0


def test_shared_budget_and_safe_import_reversal(postgres_users, signing, monkeypatch):
    user, _, runtime_url = postgres_users
    monkeypatch.setenv("DATABASE_URL", runtime_url)
    security.settings.cache_clear()
    headers = signing(user)
    assert request("GET", "/ready").json() == {"status": "ready"}
    consume_request_budget(user, "deletion", 1)
    with pytest.raises(HTTPException) as limit:
        consume_request_budget(user, "deletion", 1)
    assert limit.value.status_code == 429
    portfolio = request("POST", "/portfolios", headers=headers, json={"name": "Reversal audit"}).json()["id"]
    payload = generic(generic_row("audit-buy"))
    result = request("POST", "/imports/commit", headers=headers, files={"file": ("audit.csv", payload)},
                     data={"portfolio_id": portfolio, "options": "{}"})
    assert result.status_code == 200 and result.json()["accepted"] == 1
    run_id = result.json()["run_id"]
    reversed_run = request("POST", f"/imports/{run_id}/reverse", headers=headers)
    assert reversed_run.json() == {"reversed": True}
    assert request("POST", f"/imports/{run_id}/reverse", headers=headers).status_code == 409
    assert request("GET", f"/transactions?portfolio_id={portfolio}", headers=headers).json()["rows"] == []
