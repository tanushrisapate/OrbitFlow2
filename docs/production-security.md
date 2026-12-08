# OrbitFlow2 Production Security & Database Hardening Guide

## Authentication, Google OAuth 2.0 & Session Security

### Google OAuth 2.0 Sign-In Flow
1. Frontend renders **Continue with Google** via Google Identity Services (`VITE_GOOGLE_CLIENT_ID`) and posts only the Google ID token (`credential`) to `POST /api/v1/auth/google`.
2. Backend verifies the ID token signature, issuer (`accounts.google.com` or `https://accounts.google.com`), audience (`GOOGLE_CLIENT_ID`), expiration, and `email_verified=true` via `google-auth`.
3. Users are matched by Google's stable `sub` identifier (`users.google_sub`), or linked securely to an existing email/password account sharing the same verified email, or provisioned automatically on first login with a linked `Member` profile.
4. `POST /api/v1/auth/register` and `POST /api/v1/auth/login` support email + Argon2id password accounts without mandatory email verification.
5. `POST /api/v1/auth/forgot-password` and `POST /api/v1/auth/reset-password` return `503 Service Unavailable` because outbound transactional email delivery has been disabled.
6. Authentication endpoints are rate-limited (`SlidingWindowRateLimiter`).

---

## Required Production Environment Variables

### Backend (`backend/.env` or container environment)
- `APP_ENV=production`
- `SECRET_KEY` — cryptographically random secret, minimum 32 bytes (e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`)
- `CORS_ORIGINS` — explicit comma-separated HTTPS frontend origins (no `*` wildcard)
- `DATABASE_URL` — PostgreSQL connection string using a dedicated least-privilege database user
- `DB_SSL_MODE=require` (or `verify-full` with CA verification in managed PostgreSQL)
- `GOOGLE_CLIENT_ID` — Google OAuth 2.0 Web Client ID (must match frontend `VITE_GOOGLE_CLIENT_ID`)
- `GOOGLE_CLIENT_SECRET` — Google OAuth 2.0 Client Secret (backend-only; stored in Render/host environment variables, never exposed to frontend)
- `REFRESH_COOKIE_SECURE=true` (automatic when `APP_ENV=production`; must not be `false`)
- `REFRESH_COOKIE_SAMESITE=lax` for same-site subdomains (e.g. `app.yourdomain.com` + `api.yourdomain.com`) OR `REFRESH_COOKIE_SAMESITE=none` when frontend and backend are hosted on separate Public Suffix domains (e.g. `*.vercel.app` + `*.onrender.com`)
- `AUTO_SEED_DEMO=false` (enforced off in production; setting `true` fails startup validation)
- `TRUST_PROXY_HEADERS=true` only when deployed directly behind a trusted reverse proxy that sets/appends `X-Forwarded-For` (e.g., Render). Note that `SlidingWindowRateLimiter` uses per-process in-memory state: counters are reset on restarts/spin-downs and are not shared across multiple workers or horizontal instances (use Redis or edge/WAF rate limiting if scaling beyond a single worker).
- `AUTH_RATE_LIMIT_MAX_REQUESTS=10` and `AUTH_RATE_LIMIT_WINDOW_SECONDS=60` (applied to `/register`, `/login`, `/google`, `/refresh`, `/logout`, `/forgot-password`, and `/reset-password`)
- `LOG_LEVEL=INFO`

### Cross-Origin Deployment & Refresh Cookie Compatibility (Vercel + Render)
- **Custom subdomains (Recommended — e.g. `https://app.yourdomain.com` + `https://api.yourdomain.com`):**
  - Both origins share the same eTLD+1 site (`yourdomain.com`), so requests are cross-origin but **same-site**.
  - Use `REFRESH_COOKIE_SAMESITE=lax` and `REFRESH_COOKIE_SECURE=true`. This works reliably across all browsers including Safari ITP and private browsing.
- **Default platform domains (e.g. `https://orbitflow2.vercel.app` + `https://orbitflow2-api.onrender.com`):**
  - Both `.vercel.app` and `.onrender.com` are on the Public Suffix List, making them **cross-site**.
  - Browsers will NOT send `SameSite=Lax` cookies on cross-site `fetch(..., { credentials: 'include' })` requests. You must set `REFRESH_COOKIE_SAMESITE=none` and `REFRESH_COOKIE_SECURE=true` (over HTTPS), and note that browsers blocking third-party cookies (e.g. Safari ITP / strict Chrome incognito) may still block cross-site refresh cookies unless custom subdomains or a Vercel rewrite proxy is used.

### Frontend (`frontend/.env.production` or build-time env)
- `VITE_API_BASE_URL=https://api.example.com/api/v1`
- `VITE_GOOGLE_CLIENT_ID=<your-google-oauth-web-client-id>`

## Database Least-Privilege Role Example
Do not run the web application as PostgreSQL superuser (`postgres`):

```sql
CREATE ROLE orbitflow_app WITH LOGIN PASSWORD '<strong-password>';
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO orbitflow_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO orbitflow_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO orbitflow_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO orbitflow_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO orbitflow_app;
```

Run `alembic upgrade head` using a dedicated migration role during deployment, and run the FastAPI process using `orbitflow_app`.

## Backups & Recovery Considerations
- Enable automated daily `pg_dump` snapshots (encrypted at rest, stored off-host) or managed PostgreSQL automated snapshots + Write-Ahead Log (WAL) archiving for Point-in-Time Recovery (PITR).
- Verify backup restoration periodically against a staging database (`pg_restore` followed by `alembic current`).
- Keep `REFRESH_TOKEN_EXPIRE_DAYS` short (default `7`) and prune or rotate tokens cleanly on user compromise (`revoke_all_for_user` triggers automatically on refresh token reuse detection and password resets).
