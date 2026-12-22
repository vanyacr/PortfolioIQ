"""Open one PostgreSQL transaction per authenticated operation."""

from contextlib import contextmanager

import psycopg
from fastapi import HTTPException
from psycopg.rows import dict_row

from .security import settings


@contextmanager
def database(user_id, *, consistent=False):
    config = settings()
    if not config.database_url:
        raise HTTPException(503, "Portfolio storage is not configured on this server.")
    with psycopg.connect(config.database_url, row_factory=dict_row, prepare_threshold=None, connect_timeout=5) as conn:
        with conn.transaction():
            if consistent:
                conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            conn.execute("SET LOCAL ROLE portfolioiq_api")
            conn.execute("SET LOCAL search_path TO public, pg_catalog")
            conn.execute("SET LOCAL statement_timeout TO '8s'")
            conn.execute("SET LOCAL lock_timeout TO '4s'")
            conn.execute("SELECT set_config('request.jwt.claim.sub', %s, true)", (str(user_id),))
            conn.execute(
                "SELECT set_config('request.jwt.claims', json_build_object('sub', %s::text, 'role','authenticated')::text, true)",
                (str(user_id),),
            )
            yield conn


def lock_account(conn, user_id):
    # Serializes economic writes for the account, including imports and price writes.
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (str(user_id),))


def audit(conn, user_id, event, resource_id=None):
    conn.execute("INSERT INTO audit_events(user_id, event, resource_id) VALUES (%s, %s, %s)",
                 (user_id, event, resource_id))


def consume_request_budget(user_id, bucket, limit):
    # Commit separately so rejected or rolled-back financial operations still consume a request.
    with database(user_id) as conn:
        allowed = conn.execute("""
            INSERT INTO request_budgets AS budget(user_id, bucket, minute, requests)
            VALUES (%s, %s, date_trunc('minute', clock_timestamp()), 1)
            ON CONFLICT(user_id, bucket) DO UPDATE
            SET minute = greatest(budget.minute, EXCLUDED.minute),
                requests = CASE WHEN budget.minute < EXCLUDED.minute THEN 1 ELSE budget.requests + 1 END
            WHERE budget.minute < EXCLUDED.minute OR budget.requests < %s
            RETURNING requests
        """, (user_id, bucket, limit)).fetchone()
    if not allowed:
        raise HTTPException(429, "Too many requests. Try again in a minute.", headers={"Retry-After": "60"})


def portfolio_or_404(conn, portfolio_id, *, writable=False):
    row = conn.execute("SELECT * FROM portfolios WHERE id = %s", (portfolio_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Portfolio could not be found.")
    if writable and row["archived_at"] is not None:
        raise HTTPException(409, "Restore the archived portfolio before making changes.")
    return row
