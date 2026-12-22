# Production readiness audit

**Disposition: ready for private staging.** Public registration requires the hosted release checks in the [launch checklist](LAUNCH_CHECKLIST.md). Audit changes preserve the Next.js, FastAPI and Supabase architecture and the existing warm pastel design.

## Findings and fixes

- The highest-priority finding was availability. Request counters used caller-supplied bearer text and did not cover several expensive reads. The audited app limits ingress by peer and stores verified-account budgets in PostgreSQL across API processes.
- Password recovery now needs a recognized Auth recovery flow and a signed proof tied to the active recovered session. The proof expires after ten minutes.
- Import hardening now rejects oversized requests earlier, bounds CSV columns and rows during parsing, accepts valid quoted generic headers, and expands spreadsheet formula protection in exported text.
- Report dates use the same validation as workspace dates. Snapshot exports respect the selected interval. Financial values retain exact decimal formatting even when displayed above JavaScript’s safe integer range.
- Production mode requires explicit HTTPS origins and certificate-verifying PostgreSQL TLS. Render checks database readiness separately from process liveness. Test tools are excluded from the API runtime image.
- The generic mapper offers Indian digit grouping and common day-month-year formats. It includes a downloadable Indian-format example and explains why a holdings statement cannot reconstruct cost. At 768 px and below, filters collapse behind a keyboard-operable control, bringing valuation metrics into view.

## Verification

| Check | Evidence |
| --- | --- |
| API and PostgreSQL | 23 Pytest cases passed, including tenant isolation, shared request budgets, financial cases and reversal |
| Legacy regression | 22 local Pytest cases passed |
| Frontend unit tests | 6 Vitest cases passed, including recovery expiry and exact currency formatting |
| Frontend tooling | ESLint, strict TypeScript checks and the production Next.js build passed |
| Public browser suite | 8 Edge cases passed. The Auth case was skipped in this public runner and executed separately |
| Live Supabase browser test | 1 passed with real local signup, email verification, import preview and commitment, reset and reauthenticated deletion |
| Accessibility and layout | Axe checks and no page-level horizontal overflow on the audited dashboard at 1440, 1024, 768, 390 and 360 px |
| Docker | The FastAPI and Next.js Linux builds passed. Image configuration identifies their non-root runtime users |
| Dependencies | npm audit reported zero known advisories. Python advisory scans passed for the pins and both installed app environments after upgrading workspace pip to 26.3.1 |
| Repository review | Ignore rules verified for environments, databases, uploads and local Supabase metadata. The working source scan found no matching secret signatures. No Git history was available |

The live account test used a disposable domain address and local Mailpit. The PostgreSQL suite used a separate test database. Public browser checks covered representative navigation, filters, demo import, command palette, reports, and selected accessibility rules. This is local verification. Hosted GitHub Actions, Vercel and Render, real SMTP, and cloud backup restoration remain staging checks.

## Screenshots

| Width | Before | After |
| --- | --- | --- |
| 1440 px | [Baseline desktop](screenshots/audit/before-1440.png) | [Audited desktop](screenshots/audit/after-1440.png) |
| 1024 px | Tested in Edge | [Audited viewport](screenshots/audit/after-1024.png) |
| 768 px | Tested in Edge | [Audited tablet](screenshots/audit/after-768.png) |
| 390 px | Tested in Edge | [Audited mobile](screenshots/audit/after-390.png) |
| 360 px | [Baseline mobile](screenshots/audit/before-360.png) | [Audited mobile](screenshots/audit/after-360.png) |

See the [security audit](SECURITY_AUDIT.md), [financial worksheet](FINANCIAL_VALIDATION.md), [deployment steps and environment matrix](DEPLOYMENT.md) and [launch gates](LAUNCH_CHECKLIST.md).
