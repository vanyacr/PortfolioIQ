# PortfolioIQ

**One view of a family’s investments across accounts.**

PortfolioIQ is a full-stack portfolio analytics app built with **Next.js, FastAPI, and Supabase PostgreSQL**. It reconciles broker CSVs and manually entered trades into a ledger, then shows holdings, cost basis, allocation, and historical valuations across portfolios and family members.

[Run the demo](#run-locally) · [Architecture](#architecture) · [Financial calculations](docs/FINANCIAL_CALCULATIONS.md) · [Audit findings](docs/PRODUCTION_READINESS.md)

![PortfolioIQ synthetic dashboard showing holdings, portfolio value, and sector allocation](docs/screenshots/audit/after-1440.png)

## Why I built it

My dad wanted one place to see how our family’s stock investments were spread across accounts. The challenge was making records from different sources comparable and keeping each number traceable. PortfolioIQ normalizes those records, flags rows that need attention, and shows where missing prices prevent a complete valuation.

## What it does

- Explore a local demo without an account. It includes synthetic portfolios, trades, and reference prices. Practice imports can be previewed and reset.
- Register with Supabase Auth in a configured environment, finish onboarding and organize multiple portfolios. Manage family members through owner/account labels.
- Queue several CSV files, detect one of four synthetic broker formats or manually map a generic CSV, and validate each file before confirming.
- Manage buy and sell transactions, add dated reference prices, inspect quality findings, trace source rows, and reverse imports when the remaining ledger supports it.
- Review weighted-average accounting, cost allocation, historical replay and manual snapshots. Download seven CSV reports or print a portfolio summary.

**Two-minute walkthrough:** Open **Overview** and select a portfolio. In **Data Imports**, preview the Cedar sample. Then open **Data Quality** to see why a row was rejected and **Historical Trends** to see how missing prices affect valuation. [Data quality screenshot](docs/screenshots/saas-quality.png) · [Mobile screenshot](docs/screenshots/audit/after-360.png)

## Run locally

The synthetic demo runs without a cloud account. Use Node.js 22+ and Python 3.11+. Start these in two terminals from the repository root.

**FastAPI**

```powershell
python -m venv apps/api/.venv
./apps/api/.venv/Scripts/python.exe -m pip install --upgrade pip==26.3.1
./apps/api/.venv/Scripts/python.exe -m pip install -r apps/api/requirements.txt
./apps/api/.venv/Scripts/python.exe -m uvicorn apps.api.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

**Next.js**

```powershell
cd apps/web
npm ci
npm run dev
```

On macOS or Linux, use `apps/api/.venv/bin/python`. Once both services are running, open [the local demo](http://localhost:3000/demo) or the [FastAPI OpenAPI explorer](http://127.0.0.1:8000/docs). For a local production build, run `npm run build` followed by `npm run start -- --hostname localhost`.

For a private workspace, follow [local Supabase setup](docs/DEPLOYMENT.md#local-private-workspace). Configure the Supabase web URL and publishable key, API Auth settings, and the PostgreSQL connection for the dedicated API role. Docker Compose can also start the demo with `docker compose up --build`.

## Architecture

```mermaid
flowchart LR
    B["Browser"] --> W["Next.js App Router"]
    W --> A["Supabase Auth"]
    W --> F["FastAPI"]
    F --> A
    F --> R["PostgreSQL request role + RLS"]
    F --> D["Synthetic demo files"]
    R --> P["Portfolios, trades, prices, imports and snapshots"]
```

| Directory | Responsibility |
| --- | --- |
| `apps/web` | Next.js interface, Supabase session handling, same-origin API gateway, component and browser tests |
| `apps/api` | FastAPI, token verification, ETL, Decimal accounting and PostgreSQL access |
| `supabase/migrations` | Tenant-owned tables, composite foreign keys, indexes, constraints, RLS and role grants |
| `data/samples` | Four deterministic synthetic broker files and dated synthetic closes |
| `src/validation.py`, `src/ingestion/adapters.py` | Shared CSV validation and broker contracts |
| `docs` | Setup, accounting, data dictionary, security, SQL and interview material |

The [ETL pipeline](docs/ETL_PIPELINE.md) describes preview and commit. The [architecture](docs/ARCHITECTURE.md) and [data dictionary](docs/DATA_DICTIONARY.md) describe the database schema. The original Streamlit entry point remains available as a legacy offline utility with its own requirements and local databases. The SaaS uses its own API and database design.

## Test and verify

Install the API test tools with `python -m pip install -r apps/api/requirements-dev.txt` in the API environment.

```powershell
./apps/api/.venv/Scripts/python.exe -m pytest -q apps/api/tests
./apps/api/.venv/Scripts/python.exe -m ruff check --config apps/api/ruff.toml apps/api/app apps/api/tests
cd apps/web
npm run lint
npm run typecheck
npm run test
npm run build
```

To enable PostgreSQL integration, set `TEST_DATABASE_ADMIN_URL` to a loopback throwaway database named `portfolioiq_test`. The test creates a minimal Supabase-shaped auth schema and real RLS. For browser tests, start the built web app and API, then run `npx playwright install chromium` and `npm run test:e2e` in `apps/web`. On Windows with Edge, the repository's `scripts/smoke_saas.ps1` starts and stops both loopback servers.

The optional email/account E2E additionally requires a local Supabase and Mailpit stack. Set `PLAYWRIGHT_LOCAL_SUPABASE_URL`, `PLAYWRIGHT_SUPABASE_MAILPIT_URL` and `PLAYWRIGHT_ENABLE_ACCOUNT_DELETION=1` only against the isolated test instance. Hosted Auth, SMTP and OAuth must be verified separately.

## Deployment status and scope

**Verified locally.** The release audit passed 23 API and PostgreSQL tests, six frontend unit tests, eight public browser tests, and one live local Supabase browser test covering signup, import, password reset, and account deletion. Both container builds passed. Hosted staging is the next deployment step. [Verification report](docs/PRODUCTION_READINESS.md) · [Deployment guide](docs/DEPLOYMENT.md)

PortfolioIQ tracks INR equity buys and sells with explicit fees. It uses manually entered or imported dated reference prices. Aggregate value is unavailable when price coverage is incomplete. Corporate actions, dividends, taxes, FX, and collaborative access are outside the current scope.

## Roadmap priorities

1. Verify live Supabase signup, email recovery and deletion in a disposable staging project. Review operator identity and retention language before public registration.
2. Measure hosted performance and set up edge rate controls and privacy-safe monitoring.
3. Add audited corrections for prices and versioned snapshots for late-arriving trades.
4. Add benchmarking for larger accounts and evaluate incremental ledger replay.

Read the [five-minute walkthrough](docs/USER_GUIDE.md), [accounting examples](docs/FINANCIAL_CALCULATIONS.md), [SQL query examples](docs/SQL_QUERIES.md) and [interview preparation](docs/INTERVIEW_PREPARATION.md).
