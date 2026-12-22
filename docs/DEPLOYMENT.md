# Deployment

The public demo needs only Next.js and FastAPI. A private account needs a configured Supabase project and a PostgreSQL API login. Deploy only to accounts and resources you control. No hosted resources are created by the repository.

## Environment variables

| Name | Service | Exposure | Value |
| --- | --- | --- | --- |
| `SITE_URL` | Web | Public origin | Canonical exact web origin, such as the URL issued by Vercel |
| `API_URL` | Web server | Server configuration | FastAPI origin, issued by Render |
| `NEXT_PUBLIC_SUPABASE_URL` | Web | Public | Supabase project API URL |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Web | Public | Project publishable key, or local anon test key |
| `NEXT_PUBLIC_GOOGLE_OAUTH` | Web | Public | `true` after enabling Google in Supabase |
| `SUPABASE_URL` | API | Public URL | Same project API URL used by web |
| `SUPABASE_PUBLISHABLE_KEY` | API | Public key | Same Supabase publishable key for Auth REST calls |
| `DATABASE_URL` | API | Secret | Restricted login DSN with `sslmode=verify-full` and `sslrootcert=/etc/secrets/supabase-ca.crt` on Render |
| `SUPABASE_SERVICE_ROLE_KEY` | API | Secret | Server-only service-role JWT for verified admin account deletion |
| `CORS_ORIGINS` | API | Public config | Actual web origins, comma separated |
| `SUPPORT_EMAIL` | Web | Public | Operator support address displayed on Support |
| `PORTFOLIOIQ_ENV` | Web and API | Configuration | Set to `production` in hosted staging and production. Omit or set to `development` locally |
| `RECOVERY_COOKIE_SECRET` | Web server | Secret | Random value of at least 32 characters. Generate with `openssl rand -hex 32` and share only through server-side environment configuration |

## Local private workspace

1. Install Docker and the Supabase CLI. Run `supabase start` from the repository root. Use `supabase status` to find your local API URL, keys, database URL and Mailpit URL. Start with a dedicated development project.
2. Apply the migration through the CLI if it has not already been applied. Connect to the local project database as migration administrator and run `psql "<admin DSN>" -f scripts/provision_api_role.sql`. Use interactive `\password portfolioiq_login` in psql to set a development-only password.
3. Put FastAPI settings in a root `.env`. Use the local DB host, port and database in `DATABASE_URL` with the newly provisioned user and password. Put `SITE_URL`, `API_URL`, the three `NEXT_PUBLIC_*` variables and a generated `RECOVERY_COOKIE_SECRET` in `apps/web/.env.local`. Use localhost consistently for the web origin.
4. Start FastAPI and Next.js with the [README commands](../README.md). Sign up with a test email, open the verification message in Mailpit, finish onboarding and import a synthetic CSV.

Docker Compose can run the two app services in demo mode, or connect to a hosted test project using the same variables. For a local Supabase CLI project, run the application processes on the host so the configured Auth issuer is reachable at the same localhost URL. The app exposes the local ports on loopback in Compose.

### Windows and WSL authentication smoke test

With the official Supabase CLI and Docker running in Ubuntu WSL, start the stack from the repository root in WSL. A Docker bridge with loopback port binding keeps the development services local.

```sh
docker network inspect portfolioiq-local-auth >/dev/null 2>&1 || \
  docker network create -o com.docker.network.bridge.host_binding_ipv4=127.0.0.1 portfolioiq-local-auth
supabase start --network-id portfolioiq-local-auth
```

From Windows PowerShell, run the test helper using the CLI path available inside WSL. This uses ports 3300 and 8300, keeps credentials in the child processes' environment, and verifies email confirmation, password login, recovery, rejection of the old password, reauthentication before deletion, and rejection of sign-in after deletion.

```powershell
./scripts/test_local_auth.ps1 -SupabaseCli supabase
```

Use `-KeepRunning` to leave the verified web app and API available after the test at [local account setup](http://localhost:3300/sign-up). The runner rotates the dedicated development database login password, so stop any previous copy of the auth test app before running it again. The test sends mail only to the loopback Mailpit instance. The helper requires the standard local Supabase database port 54322 and Microsoft Edge.

## Hosted deployment sequence

This workspace does not currently contain a Git history. Once the owner approves, create a private empty repository on GitHub. From the PortfolioIQ root, initialize Git only if there is no repository, stage reviewed files, and inspect the staged list before committing.

```sh
git init -b main
git add .
git diff --cached --name-only
git commit -m "Prepare PortfolioIQ for private staging"
git remote add origin https://github.com/OWNER/REPOSITORY.git
git push -u origin main
```

For an existing repository, use its current history and configured remote. Review actual history for leaked credentials and rotate any exposed secret before pushing.

1. After the owner approves, create a private GitHub repository and push the audited source and lockfiles. Enable the PortfolioIQ SaaS workflow. Create or select a dedicated staging Supabase project. Link with `supabase link --project-ref <ref>` and run `supabase db push`. Provision the API login with the script above and an interactive password. Use the direct endpoint or a pooler that accepts custom roles, with the exact hostname and username from the selected connection mode. Download the correct CA from Database Settings. Mount it on Render as the secret file `supabase-ca.crt`, then add `?sslmode=verify-full&sslrootcert=/etc/secrets/supabase-ca.crt` to the runtime DSN. Use `&` if the DSN already has a query string. Keep migration credentials separate. Enable project SSL enforcement and confirm the selected pooler behavior. [Supabase TLS configuration](https://supabase.com/docs/guides/platform/ssl-enforcement)
2. Reserve a Vercel project URL. In Supabase Auth set the Site URL to that exact HTTPS origin and allow its exact `/auth/callback?next=/onboarding`, `/auth/callback?next=/workspace` and `/auth/callback?next=/reset-password` URLs. Configure custom SMTP and require email confirmation. Test both confirmation and recovery delivery in staging. For email templates using a token hash, target `/auth/callback` with `token_hash={{ .TokenHash }}` and type `email` or `recovery` as appropriate.
3. If Google login is desired, register an OAuth client. Use Supabase's `https://<ref>.supabase.co/auth/v1/callback` as the authorized provider callback, put the client ID and secret into the Supabase Google provider settings, and set `NEXT_PUBLIC_GOOGLE_OAUTH=true` in Vercel. Cross-check the application callback allowlist above.
4. In Render create the Docker web service from `render.yaml`, or use repository root as the build context and `apps/api/Dockerfile` as the Dockerfile. Set the API variables and the CA secret file. Use `/ready` as the deployment health check. It verifies the restricted connection and the current schema. `/health` reports process liveness. The staging account workflow verifies Auth separately. [Render health checks](https://render.com/docs/health-checks)
5. In Vercel import the repository, choose the Next.js preset with root directory `apps/web`, and set the web environment variables. Use the Render HTTPS origin for `API_URL`. Configure the exact Vercel HTTPS site origin and server-only recovery secret at build and runtime. Use separate staging Auth credentials. Keep public registration disabled until stage verification. The Vercel configuration uses the npm lockfile. [Vercel monorepo setup](https://vercel.com/docs/monorepos)
6. Verify email confirmation, reset, sign-in, logout, uploads, reports, cross-user isolation, and deletion with staging accounts. Review legal text, operator identity, backup retention, support, and account recovery with the operator. Enable public registration after those checks.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Auth setup message | Set the Supabase web URL and publishable key in the environment used by Next.js |
| Email link fails | Check the exact Auth redirect allowlist, template destination and expiration |
| Demo loads but the private workspace returns 503 | Check API variables, SQL role membership, TLS connection string and migration |
| Mutation returns 403 at the gateway | Use the exact browser origin configured as `SITE_URL` |
| Account deletion returns 503 | Configure the service-role JWT in FastAPI only and test the admin operation in staging |
| Readiness returns 503 | Verify both migrations, the non-owner login’s role membership, and the CA file and hostname in the verified TLS DSN |

## Backup, recovery and monitoring

Select backup retention and an acceptable data-loss window for the deployment. Where provider backups are unavailable, schedule encrypted logical backups using the provider’s supported export procedure. Keep them outside Git and away from application runtime permissions. Verify that the procedure includes the Auth and app data required for recovery. Supabase roles can require a new password after restore. Rehearse in an isolated target and test RLS, the API login, Auth relationships, and the effect of restoring previously deleted records before reopening access. [Supabase backup and restore](https://supabase.com/docs/guides/platform/backups)

Monitor readiness failures, service errors, 429 responses and request duration. Review Auth mail failures and storage capacity using the provider dashboards. Do not target readiness probes with the same aggressive edge limit as public browsing. Exclude access tokens, query strings on callbacks, financial payloads and raw CSVs from telemetry. The API’s PostgreSQL budgets are shared across processes. Anonymous edge protection and capacity thresholds still require configuration and measurement.

Provider documentation [Supabase local development](https://supabase.com/docs/guides/local-development), [Auth redirects](https://supabase.com/docs/guides/auth/redirect-urls), [Vercel monorepos](https://vercel.com/docs/monorepos), [Render Blueprints](https://render.com/docs/blueprint-spec).
