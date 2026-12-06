# OrbitFlow2 Production Security & Database Hardening Guide

## Email Verification & Password Recovery Architecture

### Email Verification Flow
1. `POST /api/v1/auth/register` creates a user with `is_verified=False`, `verified_at=None`, and `member_id=None` (never granting workspace or invited `Member` access before email verification).
2. A cryptographically random opaque token (`secrets.token_urlsafe(48)`) is generated, and only its SHA-256 hash (`email_verification_tokens.token_hash`) is persisted with an expiry (`EMAIL_VERIFICATION_EXPIRE_HOURS`, default `24` hours).
3. Unverified users are rejected (`403 Forbidden`) by `/auth/login`, `/auth/refresh`, and all authenticated endpoints (`get_current_user`).
4. `POST /api/v1/auth/verify-email` validates the single-use, unexpired token (`used_at IS NULL` and `expires_at > now`), marks the user verified, invalidates prior unused verification tokens, and links or creates the user's `Member` profile.
5. `POST /api/v1/auth/resend-verification` always returns a generic `200` message regardless of whether an account exists or is already verified, preventing account enumeration, while rate-limiting requests.

### Forgot Password & Reset Password Flow
1. `POST /api/v1/auth/forgot-password` always returns a generic `200` confirmation message (`"If an account exists for that email, a password reset link has been sent."`) whether or not the email exists.
2. When an active user exists, prior unused reset tokens are invalidated and a single-use token hash (`password_reset_tokens.token_hash`) is stored with a short expiry (`PASSWORD_RESET_EXPIRE_MINUTES`, default `20` minutes).
3. `POST /api/v1/auth/reset-password` validates the token, hashes the new password with Argon2id, marks the token used, revokes **all** active `refresh_tokens` for that user, and clears any refresh cookie.
4. Verification and password-reset endpoints are rate-limited (`SlidingWindowRateLimiter`), and raw tokens are never logged or returned in API responses.

### Email Provider Configuration & Development Testing
- **Development (`APP_ENV=development`):**
  - Default `EMAIL_PROVIDER=local` writes rendered email payloads (`to`, `subject`, `textBody`, `htmlBody`) into gitignored `backend/.dev_emails/` JSON files without logging tokens to stdout or API responses.
  - To test real HTTPS API delivery with Resend in development, set `EMAIL_PROVIDER=resend`, `RESEND_API_KEY=<your-resend-api-key>`, and `EMAIL_FROM` (e.g. `onboarding@resend.dev` for Resend sandbox testing or your verified domain sender).
- **Production (`APP_ENV=production`):**
  - Startup configuration (`Settings.validate_production_security`) **requires** `EMAIL_PROVIDER=resend` alongside non-empty `RESEND_API_KEY` and `EMAIL_FROM` (using the official Resend Python SDK over HTTPS, avoiding blocked outbound SMTP ports on Render Free). Misconfigured production instances fail fast at startup.
  - Set `FRONTEND_BASE_URL` to your HTTPS frontend origin (e.g. `https://app.example.com`) so verification and reset emails link to `/verify-email?token=...` and `/reset-password?token=...`.

---

## Required Production Environment Variables

### Backend (`backend/.env` or container environment)
- `APP_ENV=production`
- `SECRET_KEY` — cryptographically random secret, minimum 32 bytes (e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`)
- `CORS_ORIGINS` — explicit comma-separated HTTPS frontend origins (no `*` wildcard)
- `FRONTEND_BASE_URL` — canonical HTTPS frontend base URL (e.g. `https://app.example.com`)
- `DATABASE_URL` — PostgreSQL connection string using a dedicated least-privilege database user
- `DB_SSL_MODE=require` (or `verify-full` with CA verification in managed PostgreSQL)
- `EMAIL_PROVIDER=resend`
- `RESEND_API_KEY` — Resend API key (stored securely in Render/host environment variables, never committed)
- `EMAIL_FROM` — verified sender address in Resend (e.g. `no-reply@example.com`)
- `EMAIL_FROM_NAME` — display name (e.g. `Orbit Flow`)
- `EMAIL_VERIFICATION_EXPIRE_HOURS=24`
- `PASSWORD_RESET_EXPIRE_MINUTES=20`
- `REFRESH_COOKIE_SECURE=true` (automatic when `APP_ENV=production`; must not be `false`)
- `REFRESH_COOKIE_SAMESITE=lax` for same-site subdomains (e.g. `app.yourdomain.com` + `api.yourdomain.com`) OR `REFRESH_COOKIE_SAMESITE=none` when frontend and backend are hosted on separate Public Suffix domains (e.g. `*.vercel.app` + `*.onrender.com`)
- `AUTO_SEED_DEMO=false` (enforced off in production; setting `true` fails startup validation)
- `TRUST_PROXY_HEADERS=true` only when deployed directly behind a trusted reverse proxy that sets/appends `X-Forwarded-For` (e.g., Render). Note that `SlidingWindowRateLimiter` uses per-process in-memory state: counters are reset on restarts/spin-downs and are not shared across multiple workers or horizontal instances (use Redis or edge/WAF rate limiting if scaling beyond a single worker).
- `AUTH_RATE_LIMIT_MAX_REQUESTS=10` and `AUTH_RATE_LIMIT_WINDOW_SECONDS=60` (applied to `/register`, `/verify-email`, `/resend-verification`, `/forgot-password`, `/reset-password`, `/login`, `/refresh`, and `/logout`)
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
