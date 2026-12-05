# OrbitFlow2 Production Security & Database Hardening Guide

## Required Production Environment Variables

### Backend (`backend/.env` or container environment)
- `APP_ENV=production`
- `SECRET_KEY` — cryptographically random secret, minimum 32 bytes (e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`)
- `CORS_ORIGINS` — explicit comma-separated HTTPS frontend origins (no `*` wildcard)
- `DATABASE_URL` — PostgreSQL connection string using a dedicated least-privilege database user
- `DB_SSL_MODE=require` (or `verify-full` with CA verification in managed PostgreSQL)
- `REFRESH_COOKIE_SECURE=true` (automatic when `APP_ENV=production`; must not be `false`)
- `REFRESH_COOKIE_SAMESITE=lax` (or `none` only over HTTPS with `REFRESH_COOKIE_SECURE=true`)
- `AUTO_SEED_DEMO=false` (enforced off in production; setting `true` fails startup validation)
- `TRUST_PROXY_HEADERS=true` only when deployed directly behind a trusted reverse proxy that strips/sets `X-Forwarded-For`
- `AUTH_RATE_LIMIT_MAX_REQUESTS=10` and `AUTH_RATE_LIMIT_WINDOW_SECONDS=60`
- `LOG_LEVEL=INFO`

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
- Keep `REFRESH_TOKEN_EXPIRE_DAYS` short (default `7`) and prune or rotate tokens cleanly on user compromise (`revoke_all_for_user` triggers automatically on refresh token reuse detection).
