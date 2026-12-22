import asyncio
import csv
import io
import json
import logging
import re
import threading
import time
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated
from uuid import UUID

import httpx
import psycopg
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.datastructures import Headers

from src.ingestion.adapters import ADAPTERS
from src.validation import MAX_BYTES, InputError

from . import store
from .analytics import AccountingError, history, summarize
from .database import audit, database, lock_account, portfolio_or_404
from .demo import DEMO_DATE, SAMPLES, demo_data
from .ingestion import inspect
from .market import market_today
from .schemas import (
    DeletionInput,
    OnboardingInput,
    PortfolioEdit,
    PortfolioInput,
    PriceInput,
    ProfileInput,
    SnapshotInput,
    TradeFields,
    TradeInput,
    historical_date,
)
from .security import bearer, current_user, settings

User = Annotated[UUID, Depends(current_user)]
MAX_REQUEST = 6 * 1024 * 1024
logger = logging.getLogger("portfolioiq")


class RequestSafety:
    """Cap encoded request size, limit expensive requests, and disable private caching."""

    def __init__(self, app):
        self.app = app
        self.counters = {}
        self.lock = threading.Lock()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def protected_send(message):
            if message["type"] == "http.response.start":
                message["headers"] += [(b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff"),
                                       (b"x-frame-options", b"DENY"), (b"referrer-policy", b"no-referrer")]
            await send(message)

        path, method = scope["path"], scope["method"]
        expensive = (method not in ("GET", "HEAD", "OPTIONS") or "/report" in path
                     or path in {"/demo", "/workspace", "/quality", "/prices", "/ready"}
                     or path.startswith("/demo/"))
        if expensive:
            now = int(time.monotonic()) // 60
            # Pre-auth requests share a peer budget, regardless of caller-supplied credentials.
            key = (scope.get("client") or ["unknown"])[0]
            with self.lock:
                if len(self.counters) >= 2048:
                    self.counters = {key: value for key, value in self.counters.items() if value[0] == now}
                window, count = self.counters.get(key, (now, 0))
                count = count if window == now else 0
                limited = count >= 240 or (len(self.counters) >= 2048 and key not in self.counters)
                if not limited:
                    self.counters[key] = (now, count + 1)
            if limited:
                rejection = JSONResponse({"detail": "Too many requests. Try again in a minute."}, 429,
                                         headers={"Retry-After": "60"})
                return await rejection(scope, receive, protected_send)
        if method in ("POST", "PUT", "PATCH", "DELETE"):
            length = Headers(scope=scope).get("content-length")
            if length and length.isascii() and length.isdecimal() and (len(length) > 10 or int(length) > MAX_REQUEST):
                rejection = JSONResponse({"detail": "Request exceeds the 6 MiB limit."}, 413)
                return await rejection(scope, receive, protected_send)
            buffer = bytearray()
            try:
                async with asyncio.timeout(15):
                    while True:
                        chunk = await receive()
                        if chunk["type"] == "http.disconnect":
                            return
                        data = chunk.get("body", b"")
                        if len(buffer) + len(data) > MAX_REQUEST:
                            rejection = JSONResponse({"detail": "Request exceeds the 6 MiB limit."}, 413)
                            return await rejection(scope, receive, protected_send)
                        buffer.extend(data)
                        if not chunk.get("more_body"):
                            break
            except TimeoutError:
                rejection = JSONResponse({"detail": "The request body did not arrive in time."}, 408)
                return await rejection(scope, receive, protected_send)

            delivered = False

            async def bounded_receive():
                nonlocal delivered
                if delivered:
                    return await receive()
                delivered = True
                return {"type": "http.request", "body": bytes(buffer), "more_body": False}

            return await self.app(scope, bounded_receive, protected_send)
        return await self.app(scope, receive, protected_send)


config = settings()
production = config.portfolioiq_env == "production"
if production:
    config.require_production_settings()
app = FastAPI(title="PortfolioIQ API", version="1.0.0", docs_url=None if production else "/docs",
              redoc_url=None if production else "/redoc", openapi_url=None if production else "/openapi.json")
app.add_middleware(RequestSafety)
app.add_middleware(CORSMiddleware, allow_origins=config.allowed_origins,
                   allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])


def encoded(values, status=200):
    return JSONResponse(jsonable_encoder(values, custom_encoder={Decimal: str}), status)


@app.exception_handler(InputError)
async def invalid_csv(_request, error):
    return JSONResponse({"detail": str(error)}, 422)


@app.exception_handler(AccountingError)
async def invalid_accounting(_request, error):
    return JSONResponse({"detail": str(error)}, 409)


@app.exception_handler(RequestValidationError)
async def validation_error(_request, error):
    fields = [{"field": ".".join(map(str, issue["loc"][1:])), "message": issue["msg"]}
              for issue in error.errors()]
    return JSONResponse({"detail": "Check the highlighted input fields.", "fields": fields}, 422)


@app.exception_handler(psycopg.Error)
async def database_error(_request, error):
    if error.sqlstate == "23505":
        return JSONResponse({"detail": "A record with this name or identity already exists."}, 409)
    logger.warning("database_operation_failed", extra={"sqlstate": error.sqlstate})
    return JSONResponse({"detail": "The database could not complete the operation. Please try again."}, 503)


class Selection(BaseModel):
    portfolio_id: UUID | None = None
    owner: str | None = Field(default=None, max_length=120)
    source: str | None = Field(default=None, max_length=80)
    sector: str | None = Field(default=None, max_length=120)
    start: date | None = None
    as_of: date | None = None

    def valuation_date(self, default):
        as_of = self.as_of or default
        try:
            historical_date(as_of)
            if self.start is not None:
                historical_date(self.start)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        if self.start and self.start > as_of:
            raise HTTPException(422, "The start date must be on or before the valuation date.")
        return as_of


class DemoSelection(Selection):
    practice: str = Field(default="", max_length=40)


def apply_selection(ledger, selection, as_of):
    filters = {field: getattr(selection, field) for field in ("portfolio_id", "owner", "source", "sector")
               if getattr(selection, field) is not None}
    return [row for row in ledger if row["transaction_date"] <= as_of and
            all(row.get(field) == value for field, value in filters.items())]


def quality_summary(runs, errors):
    stats = defaultdict(lambda: dict(processed=0, accepted=0, rejected=0, duplicates=0, missing=0, latest=None))
    for run in runs:
        bucket = stats[run["source"]]
        for key in ("processed", "accepted", "rejected", "duplicates", "missing"):
            bucket[key] += run[key]
        bucket["latest"] = max(value for value in (bucket["latest"], run["created_at"]) if value is not None)
    categories, fields = defaultdict(int), defaultdict(int)
    for error in errors:
        categories[error["code"]] += 1
        for field in error["missing_fields"]:
            fields[field] += 1
    return {
        "sources": [{"source": name, **bucket,
                     "quality_pct": 100 * bucket["accepted"] / bucket["processed"],
                     "completeness_pct": 100 * (bucket["processed"] - bucket["missing"]) / bucket["processed"]}
                    for name, bucket in sorted(stats.items())],
        "categories": dict(categories), "fields": dict(fields),
    }


def workspace_payload(portfolios, ledger, prices, runs, snapshots, selection, *, demo=False):
    as_of = selection.valuation_date(DEMO_DATE if demo else market_today())
    subset = apply_selection(ledger, selection, as_of)
    active_count = sum(not portfolio["archived_at"] and
                       (not selection.portfolio_id or portfolio["id"] == selection.portfolio_id)
                       for portfolio in portfolios)
    recent = sorted(subset, key=lambda row: (row["transaction_date"], row["sequence"]), reverse=True)
    latest = recent[0]["transaction_date"] if recent else None
    return {
        **summarize(subset, prices, as_of, selection.start, active_count),
        "portfolios": portfolios, "recent": recent[:8], "last_trade_date": latest,
        "runs": runs[:8], "snapshots": snapshots[:40], "demo": demo,
        "history": history(subset, prices, as_of, selection.start),
        "filters": {key: sorted({row[key] for row in ledger}) for key in ("owner", "source", "sector")},
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def readiness():
    with database(UUID(int=0)) as conn:
        result = conn.execute("""
            SELECT NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolinherit)
                   AND session_user <> current_user AS restricted
            FROM pg_roles WHERE rolname = session_user
        """).fetchone()
        if not result or not result["restricted"]:
            raise HTTPException(503, "The configured database login is not restricted.")
        conn.execute("SELECT user_id FROM request_budgets LIMIT 0")
        conn.execute("SELECT id FROM portfolios LIMIT 0")
    return {"status": "ready"}


@app.get("/demo")
def demo_workspace(selection: Annotated[DemoSelection, Query()]):
    codes = tuple(sorted(set(selection.practice.split(",")) & set(ADAPTERS)))
    portfolios, ledger, prices, runs, _ = demo_data(codes)
    return encoded(workspace_payload(portfolios, ledger, prices, runs, [], selection, demo=True))


@app.get("/demo/{resource}")
def demo_resources(resource: str, practice: str = Query("", max_length=40), portfolio_id: UUID | None = None,
                   search: str = Query("", max_length=120), offset: int = Query(0, ge=0, le=100000),
                   limit: int = Query(20, ge=1, le=100), source: str | None = None, start: date | None = None,
                   end: date | None = None):
    _, ledger, prices, runs, errors = demo_data(tuple(sorted(set(practice.split(",")) & set(ADAPTERS))))
    if resource == "transactions":
        rows = [row for row in reversed(sorted(ledger, key=lambda row: (row["transaction_date"], row["sequence"])))
                if (not portfolio_id or row["portfolio_id"] == portfolio_id)
                and (not source or row["source"] == source)
                and (not start or row["transaction_date"] >= start)
                and (not end or row["transaction_date"] <= end)
                and search.casefold() in f"{row['ticker']} {row['company']} {row['owner']}".casefold()]
        return encoded({"rows": rows[offset:offset+limit], "has_more": len(rows) > offset + limit})
    if resource == "quality":
        if portfolio_id:
            runs = [run for run in runs if run["portfolio_id"] == portfolio_id]
            ids = {run["id"] for run in runs}
            errors = [error for error in errors if error["run_id"] in ids]
        return encoded({"runs": runs, "errors": errors, **quality_summary(runs, errors)})
    if resource == "prices":
        return encoded(prices)
    raise HTTPException(404, "Demo resource could not be found.")


@app.get("/samples/{source}")
def sample_file(source: str):
    if source not in ADAPTERS and source not in ("generic", "generic-indian", "prices"):
        raise HTTPException(404, "Sample could not be found.")
    if source in ("generic", "generic-indian"):
        name = "generic_transactions_template.csv"
        content = b"external_id,owner,ticker,company,sector,transaction_type,quantity,unit_price,fees,currency,transaction_date\n"
        if source == "generic-indian":
            name = "synthetic_indian_transactions.csv"
            content += b'example-1,Demo owner,TCS,TCS,Technology,BUY,1.5,"1,23,456.78",2.50,INR,02-01-2025\n'
    else:
        name = "synthetic_reference_prices.csv" if source == "prices" else f"synthetic_{source}_trades.csv"
        content = (SAMPLES / name).read_bytes()
    return Response(content, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/profile")
def get_profile(user: User):
    with database(user) as conn:
        return encoded(conn.execute("SELECT * FROM profiles WHERE user_id=%s", (user,)).fetchone())


@app.patch("/profile")
def change_profile(values: ProfileInput, user: User):
    with database(user) as conn:
        row = store.save_profile(conn, user, values)
        audit(conn, user, "profile.updated")
        return encoded(row)


@app.post("/onboarding")
def onboarding(values: OnboardingInput, user: User):
    with database(user) as conn:
        lock_account(conn, user)
        profile = store.save_profile(conn, user, values)
        existing = store.portfolios(conn)
        portfolio = existing[0] if existing else store.create_portfolio(conn, user, values.portfolio)
        return encoded({"profile": profile, "portfolio": portfolio})


@app.get("/portfolios")
def get_portfolios(user: User):
    with database(user) as conn:
        return encoded(store.portfolios(conn))


@app.post("/portfolios")
def add_portfolio(values: PortfolioInput, user: User):
    with database(user) as conn:
        lock_account(conn, user)
        return encoded(store.create_portfolio(conn, user, values), 201)


@app.patch("/portfolios/{portfolio_id}")
def edit_portfolio(portfolio_id: UUID, values: PortfolioEdit, user: User):
    with database(user) as conn:
        lock_account(conn, user)
        return encoded(store.update_portfolio(conn, user, portfolio_id, values))


@app.get("/workspace")
def workspace(selection: Annotated[Selection, Query()], user: User):
    with database(user, consistent=True) as conn:
        if selection.portfolio_id:
            portfolio_or_404(conn, selection.portfolio_id)
        portfolios = store.portfolios(conn)
        ledger = store.trade_ledger(conn, selection.portfolio_id)
        prices = store.prices(conn, selection.as_of)
        runs = conn.execute("""
            SELECT * FROM import_runs WHERE (%s::uuid IS NULL OR portfolio_id=%s::uuid)
            ORDER BY created_at DESC LIMIT 8
        """, (selection.portfolio_id, selection.portfolio_id)).fetchall()
        snapshots = conn.execute("""
            SELECT * FROM portfolio_snapshots WHERE portfolio_id IS NOT DISTINCT FROM %s::uuid
            ORDER BY as_of DESC LIMIT 40
        """, (selection.portfolio_id,)).fetchall()
        return encoded(workspace_payload(portfolios, ledger, prices, runs, snapshots, selection))


@app.get("/transactions")
def transactions(user: User, portfolio_id: UUID | None = None, search: str = Query("", max_length=120),
                 source: str | None = Query(None, max_length=80), start: date | None = None, end: date | None = None,
                 offset: int = Query(0, ge=0, le=100000), limit: int = Query(20, ge=1, le=100)):
    with database(user) as conn:
        if portfolio_id:
            portfolio_or_404(conn, portfolio_id)
        return encoded(store.trade_page(conn, portfolio_id, search, source, start, end, offset, limit))


@app.post("/transactions")
def create_trade(values: TradeInput, user: User):
    with database(user) as conn:
        lock_account(conn, user)
        return encoded(store.manual_trade(conn, user, values.model_dump()), 201)


@app.patch("/transactions/{trade_id}")
def edit_trade(trade_id: UUID, values: TradeFields, user: User):
    with database(user) as conn:
        lock_account(conn, user)
        return encoded(store.change_trade(conn, user, trade_id, values.model_dump()))


@app.delete("/transactions/{trade_id}")
def delete_trade(trade_id: UUID, user: User):
    with database(user) as conn:
        lock_account(conn, user)
        return encoded(store.change_trade(conn, user, trade_id))


def uploaded(file):
    if not (file.filename or "").lower().endswith(".csv"):
        raise InputError("Choose a .csv file.")
    payload = file.file.read(MAX_BYTES + 1)
    if not payload or len(payload) > MAX_BYTES:
        raise InputError("Choose a nonempty CSV up to 5 MiB.")
    return payload


@app.post("/imports/inspect")
def inspect_import(user: User, file: UploadFile = File(...)):
    return encoded(inspect(uploaded(file)))


@app.post("/imports/{mode}")
def import_csv(mode: str, user: User, portfolio_id: UUID = Form(...), options: str = Form("{}"),
               file: UploadFile = File(...)):
    if mode not in ("preview", "commit"):
        raise HTTPException(404, "Import action could not be found.")
    try:
        if len(options) > 10000:
            raise ValueError
        parameters = json.loads(options)
        if not isinstance(parameters, dict) or any(not isinstance(parameters.get(key, ""), str)
                for key in ("adapter", "date_format", "number_format", "delimiter", "source_name")):
            raise ValueError
    except (ValueError, RecursionError) as error:
        raise InputError("Choose valid import mapping options.") from error
    payload = uploaded(file)
    with database(user) as conn:
        if mode == "commit":
            lock_account(conn, user)
        return encoded(store.import_trades(conn, user, portfolio_id, payload, parameters, file.filename, commit=mode == "commit"))


@app.post("/imports/{run_id}/reverse")
def reverse(run_id: UUID, user: User):
    with database(user) as conn:
        lock_account(conn, user)
        return encoded(store.reverse_import(conn, user, run_id))


@app.get("/quality")
def quality(user: User, portfolio_id: UUID | None = None):
    with database(user) as conn:
        if portfolio_id:
            portfolio_or_404(conn, portfolio_id)
        runs, errors = store.quality(conn, portfolio_id)
        return encoded({"runs": runs[:100], "errors": errors[:200], **quality_summary(runs, errors)})


@app.get("/prices")
def prices(user: User):
    with database(user) as conn:
        return encoded(store.prices(conn))


@app.post("/prices")
def price(values: PriceInput, user: User):
    with database(user) as conn:
        lock_account(conn, user)
        created = store.put_price(conn, user, values.model_dump())
        if created:
            audit(conn, user, "price.created")
        return {"created": created}


@app.post("/prices/import")
def import_prices(user: User, file: UploadFile = File(...)):
    payload = uploaded(file)
    with database(user) as conn:
        lock_account(conn, user)
        return encoded(store.price_csv(conn, user, payload, file.filename))


@app.post("/snapshots")
def snapshot(values: SnapshotInput, user: User):
    with database(user) as conn:
        lock_account(conn, user)
        return store.snapshot(conn, user, values.portfolio_id, values.as_of)


REPORT_FIELDS = {
    "holdings": ("ticker", "company", "portfolio_name", "owner", "sector", "source", "quantity", "average_cost",
                 "reference_price", "price_date", "cost_basis", "market_value", "unrealized_pl", "allocation_pct"),
    "transactions": ("id", "portfolio_id", "portfolio_name", "owner", "source", "ticker", "company", "sector",
                     "transaction_type", "quantity", "unit_price", "fees", "currency", "transaction_date",
                     "external_id", "run_id", "source_row", "filename", "sha256", "ingestion_at"),
    "summary": ("as_of", "currency", "gross_purchases", "cost_basis", "market_value", "realized_pl",
                "unrealized_pl", "holdings_count", "portfolio_count", "priced_count"),
    "owners": ("owner", "cost_basis", "market_value", "gross_purchases", "realized_pl", "unrealized_pl"),
    "quality": ("source", "processed", "accepted", "rejected", "duplicates", "missing", "quality_pct",
                "completeness_pct", "latest"),
    "snapshots": ("as_of", "portfolio_id", "created_at", "gross_purchases", "cost_basis", "market_value", "realized_pl",
                  "unrealized_pl", "holdings_count", "priced_count"),
    "rejected": ("source", "filename", "run_id", "source_row", "code", "message", "created_at", "sha256"),
}


def csv_cell(value):
    if isinstance(value, list):
        value = ", ".join(map(str, value))
    if isinstance(value, str) and re.match(r"^(?:[\s\ufeff]*[=+@＝＋＠－-]|[\t\r\n])", value):
        return "'" + value
    return value


def csv_response(name, rows, as_of, *, demo=False):
    fields = ("report_generated_utc", "valuation_date", "report_currency", *REPORT_FIELDS[name])
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(fields)
    for row in rows:
        writer.writerow((generated, as_of, "INR", *(csv_cell(row.get(field)) for field in REPORT_FIELDS[name])))
    mode = "synthetic_" if demo else ""
    filename = f"portfolioiq_{mode}{name}_{as_of}.csv"
    return Response(output.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/demo/reports/{name}")
def demo_report(name: str, selection: Annotated[DemoSelection, Query()]):
    if name not in REPORT_FIELDS:
        raise HTTPException(404, "Report could not be found.")
    portfolios, ledger, prices, runs, errors = demo_data(tuple(sorted(set(selection.practice.split(",")) & set(ADAPTERS))))
    as_of = selection.valuation_date(DEMO_DATE)
    scoped = apply_selection(ledger, selection, as_of)
    if selection.portfolio_id:
        runs = [run for run in runs if run["portfolio_id"] == selection.portfolio_id]
        ids = {run["id"] for run in runs}
        errors = [error for error in errors if error["run_id"] in ids]
    if name == "quality":
        rows = quality_summary(runs, errors)["sources"]
    elif name == "rejected":
        rows = [error for error in errors if error["disposition"] == "rejected"]
    elif name == "transactions":
        rows = [row for row in scoped if not selection.start or row["transaction_date"] >= selection.start]
    elif name == "snapshots":
        rows = history(scoped, prices, as_of, selection.start)
    else:
        metrics = summarize(scoped, prices, as_of, selection.start, 1 if selection.portfolio_id else len(portfolios))
        rows = [{"as_of": as_of, "currency": "INR", **metrics["metrics"]}] if name == "summary" else metrics[name]
    return csv_response(name, rows, as_of, demo=True)


@app.get("/reports/{name}")
def report(name: str, selection: Annotated[Selection, Query()], user: User):
    if name not in REPORT_FIELDS:
        raise HTTPException(404, "Report could not be found.")
    as_of = selection.valuation_date(market_today())
    with database(user, consistent=True) as conn:
        if selection.portfolio_id:
            portfolio_or_404(conn, selection.portfolio_id)
        if name in ("quality", "rejected"):
            runs, errors = store.quality(conn, selection.portfolio_id)
            rows = quality_summary(runs, errors)["sources"] if name == "quality" else [
                error for error in errors if error["disposition"] == "rejected"]
        elif name == "snapshots":
            stored = conn.execute("""
                SELECT * FROM portfolio_snapshots WHERE portfolio_id IS NOT DISTINCT FROM %s::uuid
                AND as_of BETWEEN %s AND %s
                ORDER BY as_of DESC
            """, (selection.portfolio_id, selection.start or date(1900, 1, 1), as_of)).fetchall()
            rows = [{**row, **row.pop("metrics")} for row in stored]
            for row in rows:
                for field in ("realized_pl", "unrealized_pl", "market_value", "gross_purchases", "cost_basis"):
                    if row.get(field) is not None:
                        row[field] = Decimal(row[field])
        else:
            ledger = apply_selection(store.trade_ledger(conn, selection.portfolio_id), selection, as_of)
            if name == "transactions":
                rows = [row for row in ledger if not selection.start or row["transaction_date"] >= selection.start]
            else:
                count = 1 if selection.portfolio_id else sum(not p["archived_at"] for p in store.portfolios(conn))
                metrics = summarize(ledger, store.prices(conn, as_of), as_of, selection.start, count)
                rows = ([{"as_of": as_of, "currency": "INR", **metrics["metrics"]}] if name == "summary"
                        else metrics[name])
    return csv_response(name, rows, as_of)


@app.post("/account/delete")
def delete_account(values: DeletionInput, user: User, credentials=Depends(bearer)):
    config = settings()
    if not config.supabase_service_role_key or not config.supabase_publishable_key:
        raise HTTPException(503, "Account deletion requires the operator to configure the Supabase admin key.")
    auth_headers = {"apikey": config.supabase_publishable_key}
    try:
        with httpx.Client(timeout=8) as client:
            account = client.get(config.issuer + "/user", headers={
                **auth_headers, "Authorization": f"Bearer {credentials.credentials}"})
            account.raise_for_status()
            identity = account.json()
            email = identity.get("email")
            if identity.get("id") != str(user) or not email:
                raise HTTPException(403, "Your account could not be reauthenticated.")
            password = client.post(config.issuer + "/token?grant_type=password", headers=auth_headers,
                                   json={"email": email, "password": values.password})
            if not password.is_success or password.json().get("user", {}).get("id") != str(user):
                raise HTTPException(403, "Password verification failed. Passwordless accounts can first set a password using email recovery.")
            key = config.supabase_service_role_key
            response = client.delete(config.issuer + f"/admin/users/{user}",
                                     headers={"apikey": key, "Authorization": f"Bearer {key}"})
            response.raise_for_status()
    except httpx.HTTPError as error:
        raise HTTPException(503, "The identity provider could not complete account deletion.") from error
    return {"deleted": True}
