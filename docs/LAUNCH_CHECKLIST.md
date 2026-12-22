# Launch checklist

## Local release preparation

- Review the [security audit](SECURITY_AUDIT.md) and [financial validation](FINANCIAL_VALIDATION.md).
- Run Ruff, Pytest with the isolated database, npm lint, TypeScript, Vitest, Next build, Playwright, and local Docker builds.
- Review ignore rules before creating the Git repository. Inspect staged content and scan the actual history if it exists elsewhere.

## Private staging sequence

1. Create a private GitHub repository after approval. Commit reviewed source, migrations and lockfiles. Require the PortfolioIQ SaaS CI workflow before merging.
2. Select an isolated Supabase project. Apply both migrations and provision the dedicated API login. Set its password interactively and obtain the project’s database TLS configuration.
3. Create the Render Docker service from the blueprint. Configure the API variables. Check process health and database readiness over HTTPS.
4. Create the Vercel project with apps/web as its root. Enter the web variables in the [deployment matrix](DEPLOYMENT.md). Use the exact HTTPS origin for Supabase authentication redirects and API CORS.
5. Configure SMTP and require email confirmation. Test registration, recovery, login, deletion, and tenant isolation with disposable staging accounts. Test imports and exports with synthetic inputs.
6. Rehearse backup restoration in a separate target. Verify Auth relationships, RLS, the restricted role, and deletion semantics.
7. Configure edge controls and monitor readiness, 5xx and 429 responses, and duration. Exclude credential values, request bodies, and callback URLs from telemetry.

## Before accepting real users

- [ ] Owner approves the private GitHub push and staging resources.
- [ ] Hosted TLS, Auth, SMTP, callbacks and deletion pass.
- [ ] Restore rehearsal and runtime role verification succeed.
- [ ] Operator publishes accurate support, privacy, retention and terms material.
- [ ] Edge limits and staging performance are verified.
- [ ] Public registration has explicit owner approval.
