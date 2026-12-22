"""Provision the API login in the isolated local Supabase database."""

import os
import secrets

import psycopg
from psycopg import sql


def provision(admin_dsn):
    config = psycopg.conninfo.conninfo_to_dict(admin_dsn)
    if config.get("host") not in ("localhost", "127.0.0.1", "::1") or config.get("port") != "54322":
        raise ValueError("Expected a loopback Supabase CLI database on port 54322.")
    password = secrets.token_urlsafe(32)
    with psycopg.connect(admin_dsn) as conn:
        if conn.execute("SELECT to_regclass('public.portfolios')").fetchone()[0] is None:
            raise ValueError("The PortfolioIQ migration has not been applied to local Supabase.")
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'portfolioiq_login'").fetchone():
            conn.execute("CREATE ROLE portfolioiq_login LOGIN NOINHERIT NOBYPASSRLS")
        conn.execute(sql.SQL("ALTER ROLE portfolioiq_login PASSWORD {}").format(sql.Literal(password)))
        conn.execute("GRANT portfolioiq_api TO portfolioiq_login")
    return psycopg.conninfo.make_conninfo(admin_dsn, user="portfolioiq_login", password=password)


if __name__ == "__main__":
    print(provision(os.environ["PORTFOLIOIQ_LOCAL_ADMIN_DSN"]))
