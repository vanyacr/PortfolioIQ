# Security audit

The audit covered the Next.js gateway, Auth workflows, FastAPI, PostgreSQL policies, and CSV parsing and exports. Verification used disposable local accounts and databases. The legacy Streamlit app remains a local utility.

| Priority | Finding | Resolution |
| --- | --- | --- |
| High · availability | Expensive-request counters used caller-controlled bearer text, were process-local and omitted dashboard and quality reads. | Use the server-observed peer for ingress and an atomic PostgreSQL budget for expensive authenticated operations. Deletion reauthentication has a separate lower budget. |
| Medium | A caller-controlled callback destination and fixed marker governed recovery. | Verify recovery context and require a server-signed proof bound to the recovered access token with a ten-minute expiry. |
| Medium | Report dates bypassed workspace validation. Snapshot exports ignored the selected dates. | Share date validation across the workspace and reports. Filter saved snapshots by start and end dates. |
| Medium | CSV limits ran after unnecessary rows had been collected. Formula handling missed BOM and fullwidth prefix variants. | Enforce row and column limits during parsing and expand CSV text escaping. Keep numeric losses numeric. |
| Medium | Production configuration allowed unverified database TLS and ambiguous origins. Health did not distinguish a live process from a bad database setup. | Require explicit HTTPS origins and certificate-verified SQL transport in production mode. Add a restricted-role/schema readiness check. |

Next.js verifies Supabase claims before rendering private pages and forwarding bearer tokens. Cookies are HttpOnly and SameSite=Lax, with Secure on HTTPS. The gateway requires the exact origin for mutations, restricts callback destinations and applies no-store to private responses. It has no service worker.

FastAPI validates signature, algorithm, issuer, audience, expiry, subject and role. The database role is scoped to the verified UUID. SQL values use bound parameters. Tenant tables force RLS, restrict direct REST privileges, and enforce composite foreign keys. Disposable PostgreSQL tests attempt cross-user reads, edits, deletes, report exports and portfolio associations.

CSV requests have bounded encoded size, a receive deadline and strict decoding and parser limits. Files are processed transiently. Accepted rows retain provenance and rejects retain findings. The application creates no stored objects or public file links. Account deletion reauthenticates against Supabase, checks the verified identity, and uses database cascades to remove tenant records and budgets.

React renders CSV cells as text. Response headers restrict framing and content sniffing. FastAPI disables deployed access logging, logs a generic database failure code, and omits SQL values. Next.js suppresses development server action arguments and callback URLs.

## Remaining risks

- Verify managed TLS, hosted Auth and SMTP, and exact HTTPS redirects in staging.
- The process-local ingress budget sees the immediate peer. A proxy can aggregate users. Add edge controls for public traffic and monitor 429s. Authenticated budgets persist across API processes.
- Existing CSP permits inline scripts and styles. Nonce-based CSP is further hardening. No external penetration test or capacity test was performed.
- Advisory tools report known findings at scan time. The working directory contains no Git repository, so committed history could not be scanned.
