# PortfolioIQ interview preparation

## Product and frontend

1. **What problem does PortfolioIQ solve?**\
   It turns broker CSVs into a single ledger that connects owner-level holdings, transaction provenance, and as-of portfolio values.
2. **How are public and private routes organized?**\
   Next.js App Router has public marketing and auth pages, a synthetic demo subtree, and a server-protected private workspace subtree.
3. **Why share the workspace shell?**\
   The same navigation and reporting components let visitors understand how the private product behaves while using isolated synthetic inputs.
4. **How does the homepage preview get its data?**\
   It queries the public demo endpoint and presents the same calculations used in the workspace.
5. **Why use Tailwind and semantic CSS tokens together?**\
   Utilities cover local layout. CSS variables define reusable brand colors, surfaces, spacing, and motion timing.
6. **What do Radix primitives provide?**\
   The dialog and dropdown primitives provide accessible names, focus management, keyboard dismissal, and interaction patterns.
7. **Where is motion used?**\
   Route transitions fade the workspace content in. CSS handles button feedback and card hover, and both honor reduced-motion preferences.
8. **How do queries refresh after writes?**\
   TanStack Query invalidates entries scoped to the current mode after an import or edit. The active filters remain in workspace state.
9. **What makes the app usable on phones?**\
   The sidebar becomes a draw-over navigation panel, cards stack, and table regions scroll within the page width.
10. **How is printable output delivered?**\
    The reports view uses print CSS to show a compact report with generation date, valuation date, currency and metric definitions.

## Authentication and security

11. **Who stores account passwords?**\
    Supabase Auth manages passwords. PortfolioIQ passes credentials only to Supabase endpoints for authentication or reauthentication.
12. **How is a private route protected?**\
    Next's proxy verifies cookie-backed claims and redirects unauthenticated requests. The server layout and data gateway verify session state again.
13. **Why verify the token in FastAPI as well?**\
    FastAPI is a separate service with a public network endpoint. It independently checks authenticity before identifying the database tenant.
14. **What token properties are validated?**\
    Signature, issuer, authenticated audience, role, non-anonymous status, UUID subject and expiry. Legacy symmetric tokens require a successful Auth user lookup.
15. **What role does the service key play?**\
    It is confined to the account deletion call after password reauthentication. Ordinary portfolio queries use a non-owner database role.
16. **How are mutating browser requests protected against CSRF?**\
    The gateway checks the exact origin before forwarding a write. The separate API accepts bearer authorization independently of browser cookies.
17. **Why are API responses marked no-store?**\
    Portfolio responses may contain sensitive data. Private responses should stay out of shared caches.
18. **Does the installable app save private responses offline?**\
    The manifest and icons support installation where the browser allows it. The app does not register a private data cache.
19. **What happens after account deletion?**\
    The Supabase Auth user is removed and foreign keys cascade to user-scoped records. Hosting backup retention is a separate operator decision.
20. **How do you test tenant isolation?**\
    The suite executes real PostgreSQL RLS policies, signs short-lived test tokens for two tenants, and attempts cross-account reads, edits, deletes and exports.
21. **What is missing from production security verification?**\
    Hosted Auth and SMTP behavior need staging tests. Per-process throttling should be extended with a shared edge limiter for multi-instance deployment.

## PostgreSQL and deployment

22. **How does the request subject reach PostgreSQL?**\
    FastAPI sets a transaction-local claim after token verification and uses a non-owner role that is subject to RLS.
23. **Why use composite foreign keys?**\
    They reject associations between portfolio, owner, transaction or import records that belong to different users.
24. **Why use PostgreSQL numeric columns?**\
    Decimal precision matters for prices, quantities and fees. PostgreSQL stores their exact input values with bounded scale.
25. **Which fields determine transaction identity?**\
    User, portfolio, source, identity namespace and external ID or fingerprint form the unique identity.
26. **Why use a per-account advisory lock?**\
    Concurrent writes can both look valid against an old ledger. The lock serializes validation and mutations for that account.
27. **What is repeatable read used for?**\
    The dashboard's portfolio, ledger and price reads come from one database snapshot, which avoids mixing pre- and post-import data.
28. **How are snapshots idempotent?**\
    A per-date unique index handles consolidated snapshots and another handles portfolio-specific snapshots. Inserting the same logical snapshot returns its existing state.
29. **Why deploy web and API separately?**\
    Vercel runs the Next.js application while Render can run a conventional Python container. Each deployment can be tested and updated independently.
30. **Where are credentials configured?**\
    The web gets the publishable Auth configuration and API origin. FastAPI receives the database DSN and server-side admin key.

## CSV and governance

31. **What does the generic mapper do?**\
    It suggests fields by header aliases and lets the user replace each mapping, choose a date format and specify number conventions.
32. **Where is validation repeated?**\
    Preview checks the current ledger without writing. Confirm reruns the same checks under the account lock before saving.
33. **What happens to duplicates and rejects?**\
    They become audit findings with source rows and reasons. Accepted fills have their own provenance.
34. **Can two identical trades both be valid?**\
    Yes. Distinct external IDs distinguish legitimate fills with identical date, quantity and price.
35. **What are the limitations of fingerprints?**\
    Two matching fills without IDs cannot be reliably distinguished. Using an external broker identifier provides a stronger key.
36. **How does reversal protect later trades?**\
    It removes the candidate run from a trial replay and refuses reversal if any remaining historical position becomes negative.
37. **How are rejected rows audited without keeping the original files?**\
    The app stores their run, logical source line, error code, disposition and missing field names. The operator can locate exact cells in their original copy.
38. **What is the quality score?**\
    Accepted divided by processed. Completeness separately measures how many records contain every required value.
39. **How do you guard CSV exports?**\
    Text that starts with a spreadsheet formula prefix is escaped. Numeric report values keep their numeric representation.

## Accounting and analytics

40. **How are buy fees treated?**\
    They increase open cost. Gross purchases remain the trade consideration before fees.
41. **How are sell fees treated?**\
    They reduce sale proceeds before subtracting the cost removed at the current moving average.
42. **Why replay rather than aggregate buys and sells in a single groupby?**\
    Each sale's cost depends on the inventory immediately before the sale. Groupby is useful after the position state has been derived.
43. **What prevents historical look-ahead?**\
    Each date caps both transaction and reference-price eligibility. The engine selects the latest quote within that cutoff.
44. **What does an unavailable market value mean?**\
    At least one selected open position has no eligible dated price. The app reports known quantities and open cost while withholding the aggregate valuation.
45. **How is concentration measured?**\
    Open cost is grouped across positions by ticker. The largest share and sum of squared shares describe concentration.
46. **What accounting features are outside scope?**\
    FX, corporate actions, dividends and tax calculations are excluded. The portfolio figures describe holdings and P/L under the documented method.
