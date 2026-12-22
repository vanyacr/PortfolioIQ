# Security model

## Request path

Next.js uses Supabase SSR cookies and verifies claims on private pages and its same-origin data gateway. The gateway forwards the raw verified session token only to the configured FastAPI service. Mutating requests must have the configured site origin. Next.js server actions handle authentication forms. Private API responses use `Cache-Control: private, no-store`, and no service worker caches private responses.

FastAPI verifies permitted asymmetric signatures using Supabase JWKS and checks issuer, authenticated audience, subject, expiry and role. For a legacy HS256 deployment it validates the token with Supabase Auth and checks the verified user's identity and claims. API operations derive the user from the token.

The database login uses a dedicated non-owner, non-bypass role. Inside each transaction it drops into `portfolioiq_api` and sets the verified subject in a local PostgreSQL setting. RLS applies that subject to every user-owned table. Composite foreign keys tie portfolios, owners, trades and import runs to the same user. Supabase's public REST roles have no direct table privileges. Never give a browser or an end user the dedicated SQL login.

## Data handling

- CSV files have bounded request, file and row sizes. Accepted trade fields and provenance are stored. Raw quarantine rows and brokerage passwords are not collected. A private storage bucket is unnecessary for this design.
- SQL values use bound parameters. CSV text that could start a spreadsheet formula is escaped.
- Credential secrets stay in platform environment variables. The Supabase service-role key is reserved for account deletion, after the API verifies a current session and reauthenticates the password against Supabase Auth.
- Audit events record action and resource identifiers. The backend disables access logs in the production start command to avoid logging user search and filter values.
- Public demo queries run against bundled source files in memory. They have no authentication or database dependencies and cannot mutate production data.
- Expensive routes are rate-limited per bearer hash or client address per process. For multiple replicas, add a shared edge rate limiter before accepting public traffic. Configure provider-level sign-up and email throttling separately.

## Verification boundaries

The integration suite executes the migration on isolated PostgreSQL and uses two different signed test identities. It checks cross-user reads, mutation, deletion, imports and CSV export. This native PostgreSQL fixture supplies the minimal Supabase roles and `auth.users` table. It exercises actual RLS and composite foreign keys independently of hosted Supabase. Separate tests verify bad signatures, expiry, issuer, audience and unauthenticated access rejection.

Live registration, verification email delivery, password recovery, Google OAuth and the Auth admin deletion flow require a local Supabase stack or staging project. Follow the deployment checklist with test accounts before enabling public sign-ups. The project has no independent security audit or regulatory certification.
