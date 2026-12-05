# CODEPHANTOM AI — Security & deployment notes

This is a portfolio/developer project, **not** a fully independently audited multi-tenant SaaS service. Review these points before inviting public users.

- Never commit `.env`, API keys, Google secrets, Flask `SECRET_KEY`, SQLite databases or user-uploaded data.
- `APP_ENV=production` requires `SECRET_KEY`. The Render Blueprint generates this environment variable.
- The **local code runner is never allowed in production or on Render**, even if `LOCAL_RUN=1` is explicitly requested. It executes untrusted code without OS/container isolation and would be unsafe on a public host.
- Docker execution is isolated for local use when Docker is available and configured. Render native Python services cannot use that local Docker backend. A separate, trustworthy, isolated execution service (JDoodle or Judge0) is needed for public code execution.
- The free Render service uses ephemeral SQLite. Its session epoch invalidates cookies associated with an old DB when the DB is recreated, but that **does not restore lost user data**.
- For durable user data use a paid Render persistent disk at `/var/data` with `DATABASE_PATH=/var/data/codephantom.db` and backups, or plan a separate relational DB migration.
- OAuth credentials must be restricted to the correct redirect URI; Google email accounts are not silently linked to existing password accounts.
- Verify TLS, proxy configuration (`TRUST_PROXY=1` only when behind Render), logs, rate limits, security headers, upload restrictions and your external API providers' quotas.
- Ordinary HTTP request bodies are capped at 3 MiB; multipart project ZIP upload requests may be up to 26 MiB, with a 25 MB archive limit and additional internal extraction limits.
- `REDIS_URL` is recommended if scaling beyond one worker to share rate limits. The Render free Blueprint uses one worker.
- Browser microphone policy is `microphone=(self)`, camera and geolocation are disabled. Allow microphone from site/browser and OS settings.
- Before a broad public launch, get an independent security review of authentication/authorization, CSRF, file import, rate limiting, sandboxing and third-party API usage.
