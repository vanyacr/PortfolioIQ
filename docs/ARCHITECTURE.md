# SaaS architecture

```mermaid
flowchart LR
    U["Browser"] --> N["Next App Router and React"]
    N -- "SSR cookie validation" --> S["Supabase Auth"]
    N -- "Same-origin gateway forwards JWT" --> F["FastAPI"]
    F -- "Verify issuer, audience and signature" --> S
    F -- "Verified subject and RLS role" --> P["Supabase PostgreSQL"]
    F --> E["CSV adapters + validation"]
    F --> V["Decimal valuation + Pandas analytics"]
    F --> T["Stateless synthetic demo"]
```

| Component | Decision |
| --- | --- |
| Next.js | Public routes, SSR account gates and a single gateway for same-origin data reads and writes |
| React | One workspace shell across demo and private routes, with scoped queries and responsive navigation |
| FastAPI | Modular ingestion, financial calculation, report export and a documented OpenAPI surface |
| PostgreSQL | Tenant isolation is enforced with permissions, row-level policies and composite relationships |
| Supabase Auth | Email, session, recovery and optional Google identity verified on the server |
| Local file parsing | Original uploads are processed temporarily. The database retains accepted fields and row findings |

## Schema at a glance

```mermaid
erDiagram
    AUTH_USERS ||--o| PROFILES : owns
    AUTH_USERS ||--o{ PORTFOLIOS : owns
    AUTH_USERS ||--o{ SECURITIES : defines
    AUTH_USERS ||--o{ AUDIT_EVENTS : generates
    PORTFOLIOS ||--o{ PORTFOLIO_OWNERS : contains
    PORTFOLIOS ||--o{ TRANSACTIONS : contains
    PORTFOLIOS ||--o{ IMPORT_RUNS : receives
    PORTFOLIOS ||--o{ PORTFOLIO_SNAPSHOTS : saves
    PORTFOLIO_OWNERS ||--o{ TRANSACTIONS : labels
    IMPORT_RUNS ||--o{ IMPORT_ERRORS : records
    IMPORT_RUNS o|--o{ TRANSACTIONS : provides
    SECURITIES ||--o{ TRANSACTIONS : identifies
    SECURITIES ||--o{ REFERENCE_PRICES : prices
```

Owners and security descriptions are tenant-local. A user's imported ticker metadata cannot change another user's portfolio. The migration defines foreign-key enforcement for cross-portfolio and cross-user relationships and RLS for both reads and writes.

## Ledgers and operations

A write obtains an account lock before reviewing affected trades. The writer validates the outcome and stores it in one transaction. Trade edits and import reversals replay the surviving chronological ledger before mutating rows. The lock prevents concurrent edits from introducing inconsistent holdings. Stable transaction sequences break same-day ties. Price and snapshot writes are idempotent within their logical keys.

The workspace uses a repeatable-read transaction for dashboard inputs. Pandas handles grouped allocations and chart dates. Decimal carries money through valuation. NumPy computes concentration from the final weights. The public demo parses the same fixtures through the import adapters and has no connection to the private role. The browser only holds which bundled practice imports to include in that demo request.

Hosted Next.js can scale independently of FastAPI. The current design assumes moderate account sizes, per-process request budgets and a single primary PostgreSQL instance. Distributed limits and incremental replay are follow-up work.
