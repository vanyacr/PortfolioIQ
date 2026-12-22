"""Tenant-scoped SQL operations. All values are bound and RLS remains active."""

from uuid import uuid4

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from .analytics import require_chronology, summarize
from .database import audit, portfolio_or_404
from .ingestion import batch_counts, batch_filename, checked_batch, parse_prices, parse_trades
from .market import market_today

TRADE_SELECT = """
SELECT t.*, o.name AS owner, p.name AS portfolio_name, s.company, s.sector, r.filename, r.sha256
FROM transactions t
JOIN portfolio_owners o ON (o.user_id,o.portfolio_id,o.id) = (t.user_id,t.portfolio_id,t.owner_id)
JOIN portfolios p ON (p.user_id,p.id) = (t.user_id,t.portfolio_id)
JOIN securities s ON (s.user_id,s.ticker) = (t.user_id,t.ticker)
LEFT JOIN import_runs r ON r.id = t.run_id
"""
INSERT_TRADE = """
INSERT INTO transactions(user_id,owner_id,portfolio_id,ticker,source,transaction_type,quantity,
     unit_price,fees,transaction_date,external_id,identity_kind,identity_key,run_id,source_row)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
"""
TRADE_FIELDS = (
    "portfolio_id", "ticker", "source", "transaction_type", "quantity", "unit_price", "fees",
    "transaction_date", "external_id", "identity_kind", "identity_key",
)


def portfolios(conn):
    return conn.execute("SELECT * FROM portfolios ORDER BY created_at, id").fetchall()


def create_portfolio(conn, user, values):
    row = conn.execute(
        "INSERT INTO portfolios(user_id,name,color,icon) VALUES (%s,%s,%s,%s) RETURNING *",
        (user, values.name, values.color, values.icon),
    ).fetchone()
    audit(conn, user, "portfolio.created", row["id"])
    return row


def update_portfolio(conn, user, portfolio_id, values):
    portfolio_or_404(conn, portfolio_id)
    row = conn.execute("""
        UPDATE portfolios SET name=%s,color=%s,icon=%s,
            archived_at=CASE WHEN %s THEN COALESCE(archived_at, now()) ELSE NULL END
        WHERE id=%s RETURNING *
    """, (values.name, values.color, values.icon, values.archived, portfolio_id)).fetchone()
    audit(conn, user, "portfolio.updated", portfolio_id)
    return row


def save_profile(conn, user, values):
    return conn.execute("""
        INSERT INTO profiles(user_id,display_name,purpose,currency,market) VALUES (%s,%s,%s,%s,%s)
        ON CONFLICT(user_id) DO UPDATE SET display_name=EXCLUDED.display_name,purpose=EXCLUDED.purpose
        RETURNING *
    """, (user, values.display_name, values.purpose, values.currency, values.market)).fetchone()


def trade_ledger(conn, portfolio_id=None, *, active=True):
    where = "WHERE t.portfolio_id=%s" if portfolio_id else ("WHERE p.archived_at IS NULL" if active else "")
    args = (portfolio_id,) if portfolio_id else ()
    return conn.execute(TRADE_SELECT + where + " ORDER BY t.transaction_date,t.sequence", args).fetchall()


def trade_page(conn, portfolio_id, query, source, start, end, offset, limit):
    clauses, args = ["(%s::uuid IS NULL OR t.portfolio_id=%s::uuid)"], [portfolio_id, portfolio_id]
    if query:
        clauses.append("strpos(lower(concat_ws(' ',t.ticker,s.company,o.name,p.name)),lower(%s)) > 0")
        args.append(query)
    if source:
        clauses.append("t.source=%s")
        args.append(source)
    if start:
        clauses.append("t.transaction_date >= %s")
        args.append(start)
    if end:
        clauses.append("t.transaction_date <= %s")
        args.append(end)
    where = " WHERE " + " AND ".join(clauses)
    rows = conn.execute(
        TRADE_SELECT + where + " ORDER BY t.transaction_date DESC,t.sequence DESC OFFSET %s LIMIT %s",
        (*args, offset, limit + 1),
    ).fetchall()
    return {"rows": rows[:limit], "has_more": len(rows) > limit}


def security_master(conn):
    return {row["ticker"]: (row["company"], row["sector"])
            for row in conn.execute("SELECT ticker,company,sector FROM securities")}


def put_security(conn, user, trade):
    row = conn.execute("SELECT company,sector FROM securities WHERE ticker=%s", (trade["ticker"],)).fetchone()
    if row:
        if any(row[field].casefold() != trade[field].casefold() for field in ("company", "sector")):
            raise HTTPException(409, "Company or sector differs from the existing ticker record.")
        return
    conn.execute("INSERT INTO securities(user_id,ticker,company,sector) VALUES (%s,%s,%s,%s)",
                 (user, trade["ticker"], trade["company"], trade["sector"]))


def put_owner(conn, user, trade):
    return conn.execute("""
        INSERT INTO portfolio_owners(user_id,portfolio_id,name) VALUES (%s,%s,%s)
        ON CONFLICT(user_id,portfolio_id,name) DO UPDATE SET name=EXCLUDED.name RETURNING id
    """, (user, trade["portfolio_id"], trade["owner"])).fetchone()["id"]


def insert_trade(conn, user, trade, run_id=None):
    put_security(conn, user, trade)
    owner_id = put_owner(conn, user, trade)
    row = conn.execute(
        INSERT_TRADE + " RETURNING id",
        (user, owner_id, *(trade[field] for field in TRADE_FIELDS), run_id, trade.get("source_row")),
    ).fetchone()
    return row["id"]


def insert_batch(conn, user, portfolio_id, accepted, run_id):
    if not accepted:
        return
    metadata = {row["ticker"]: (row["company"], row["sector"]) for row in accepted}
    owners = sorted({row["owner"] for row in accepted})
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO securities(user_id,ticker,company,sector) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            [(user, ticker, *values) for ticker, values in metadata.items()],
        )
        cursor.executemany(
            "INSERT INTO portfolio_owners(user_id,portfolio_id,name) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
            [(user, portfolio_id, owner) for owner in owners],
        )
        owner_ids = {row["name"]: row["id"] for row in conn.execute(
            "SELECT name,id FROM portfolio_owners WHERE portfolio_id=%s", (portfolio_id,)
        )}
        cursor.executemany(
            INSERT_TRADE,
            [(user, owner_ids[trade["owner"]], *(trade[field] for field in TRADE_FIELDS), run_id, trade["source_row"])
             for trade in accepted],
        )


def manual_trade(conn, user, trade):
    portfolio_or_404(conn, trade["portfolio_id"], writable=True)
    existing = trade_ledger(conn, trade["portfolio_id"])
    sequence = max((row["sequence"] for row in existing), default=0) + 1
    require_chronology([*existing, {**trade, "sequence": sequence}])
    trade_id = insert_trade(conn, user, {**trade, "external_id": None, "identity_kind": "manual",
                                          "identity_key": str(uuid4())})
    audit(conn, user, "trade.created", trade_id)
    return {"id": trade_id}


def change_trade(conn, user, trade_id, values=None):
    current = conn.execute(TRADE_SELECT + " WHERE t.id=%s", (trade_id,)).fetchone()
    if not current:
        raise HTTPException(404, "Transaction could not be found.")
    portfolio_id = current["portfolio_id"]
    portfolio_or_404(conn, portfolio_id, writable=True)
    ledger = [row for row in trade_ledger(conn, portfolio_id) if row["id"] != trade_id]
    if values is None:
        require_chronology(ledger)
        conn.execute("DELETE FROM transactions WHERE id=%s", (trade_id,))
        audit(conn, user, "trade.deleted", trade_id)
        return {"deleted": True}
    if current["run_id"] and values["source"] != current["source"]:
        raise HTTPException(409, "An imported trade must retain its original source.")
    updated = {**current, **values, "portfolio_id": portfolio_id}
    require_chronology([*ledger, updated])
    put_security(conn, user, updated)
    owner_id = put_owner(conn, user, updated)
    fields = ("ticker", "source", "transaction_type", "quantity", "unit_price", "fees", "transaction_date")
    conn.execute("""
        UPDATE transactions SET owner_id=%s,ticker=%s,source=%s,transaction_type=%s,quantity=%s,
            unit_price=%s,fees=%s,transaction_date=%s WHERE id=%s
    """, (owner_id, *(updated[field] for field in fields), trade_id))
    audit(conn, user, "trade.updated", trade_id)
    return {"id": trade_id}


def import_trades(conn, user, portfolio_id, payload, options, filename, *, commit):
    portfolio_or_404(conn, portfolio_id, writable=True)
    source, processed, candidates, findings = parse_trades(payload, portfolio_id, options)
    existing = trade_ledger(conn, portfolio_id)
    accepted, findings = checked_batch(candidates, findings, existing, security_master(conn))
    counts = batch_counts(processed, accepted, findings)
    result = {"filename": batch_filename(filename), "source": source, **counts,
              "preview": accepted[:12], "findings": findings[:40]}
    if not commit:
        return result
    import hashlib

    run = conn.execute("""
        INSERT INTO import_runs(user_id,portfolio_id,filename,sha256,source,processed,accepted,rejected,duplicates,missing)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
    """, (user, portfolio_id, result["filename"], hashlib.sha256(payload).hexdigest(), source,
          *(counts[key] for key in ("processed", "accepted", "rejected", "duplicates", "missing")))).fetchone()
    insert_batch(conn, user, portfolio_id, accepted, run["id"])
    if findings:
        with conn.cursor() as cursor:
            cursor.executemany("""
                INSERT INTO import_errors(user_id,portfolio_id,run_id,source_row,disposition,code,message,missing_fields)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            """, [(user, portfolio_id, run["id"], *(
                row[field] for field in ("source_row", "disposition", "code", "message", "missing_fields")
            )) for row in findings])
    audit(conn, user, "import.committed", run["id"])
    return {**result, "run_id": run["id"]}


def reverse_import(conn, user, run_id):
    run = conn.execute("SELECT * FROM import_runs WHERE id=%s", (run_id,)).fetchone()
    if not run:
        raise HTTPException(404, "Import could not be found.")
    portfolio_or_404(conn, run["portfolio_id"], writable=True)
    if run["reversed_at"]:
        raise HTTPException(409, "This import has already been reversed.")
    require_chronology([row for row in trade_ledger(conn, run["portfolio_id"]) if row["run_id"] != run_id])
    conn.execute("DELETE FROM transactions WHERE run_id=%s", (run_id,))
    conn.execute("UPDATE import_runs SET reversed_at=now() WHERE id=%s", (run_id,))
    audit(conn, user, "import.reversed", run_id)
    return {"reversed": True}


def put_price(conn, user, values, *, origin="manual", filename=None, sha=None, source_row=None):
    if conn.execute("SELECT ticker FROM securities WHERE ticker=%s", (values["ticker"],)).fetchone() is None:
        raise HTTPException(422, "Add a trade for this ticker before entering a reference price.")
    existing = conn.execute("SELECT close_price FROM reference_prices WHERE ticker=%s AND price_date=%s",
                            (values["ticker"], values["price_date"])).fetchone()
    if existing:
        if existing["close_price"] != values["close_price"]:
            raise HTTPException(409, "A different reference price already exists for this ticker and date.")
        return False
    conn.execute("""
        INSERT INTO reference_prices(user_id,ticker,price_date,close_price,origin,filename,file_sha256,source_row)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
    """, (user, values["ticker"], values["price_date"], values["close_price"], origin, filename, sha, source_row))
    return True


def price_csv(conn, user, payload, filename):
    import hashlib

    rows, findings = parse_prices(payload)
    inserted, duplicate = 0, 0
    sha = hashlib.sha256(payload).hexdigest()
    for row in rows:
        try:
            if put_price(conn, user, row, origin="csv", filename=batch_filename(filename), sha=sha,
                         source_row=row["source_row"]):
                inserted += 1
            else:
                duplicate += 1
        except HTTPException as error:
            findings.append({"source_row": row["source_row"], "code": "price_conflict", "message": error.detail})
    audit(conn, user, "prices.imported")
    return {"accepted": inserted, "duplicates": duplicate, "rejected": len(findings), "findings": findings[:40]}


def prices(conn, through=None):
    return conn.execute(
        "SELECT * FROM reference_prices WHERE price_date <= %s ORDER BY price_date,ticker",
        (through or market_today(),),
    ).fetchall()


def quality(conn, portfolio_id=None):
    condition = "WHERE portfolio_id=%s" if portfolio_id else ""
    args = (portfolio_id,) if portfolio_id else ()
    runs = conn.execute("SELECT * FROM import_runs " + condition + " ORDER BY created_at DESC", args).fetchall()
    errors = conn.execute("""
        SELECT e.*, r.filename, r.source, r.sha256, r.created_at
        FROM import_errors e JOIN import_runs r ON r.id=e.run_id
    """ + ("WHERE e.portfolio_id=%s" if portfolio_id else "") + " ORDER BY r.created_at DESC,e.source_row", args).fetchall()
    return runs, errors


def snapshot(conn, user, portfolio_id, as_of):
    if portfolio_id:
        portfolio_or_404(conn, portfolio_id)
    ledger = [row for row in trade_ledger(conn, portfolio_id) if row["transaction_date"] <= as_of]
    if not ledger:
        raise HTTPException(422, "Add a trade on or before the snapshot date.")
    active_count = sum(not item["archived_at"] and (portfolio_id is None or item["id"] == portfolio_id)
                       for item in portfolios(conn))
    result = summarize(ledger, prices(conn, as_of), as_of, portfolio_count=active_count)
    metrics = {field: str(value) if hasattr(value, "as_tuple") else value
               for field, value in result["metrics"].items()}
    created = conn.execute("""
        INSERT INTO portfolio_snapshots(user_id,portfolio_id,as_of,metrics)
        VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id
    """, (user, portfolio_id, as_of, Jsonb(metrics))).fetchone()
    if created:
        audit(conn, user, "snapshot.created", created["id"])
    return {"created": bool(created)}
