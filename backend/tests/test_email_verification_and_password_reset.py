from datetime import datetime, timedelta, timezone
import json

from app.core.config import Settings
from app.core.security import create_access_token, hash_token
from app.models import EmailVerificationToken, PasswordResetToken, User
from app.services import EmailDeliveryError, LocalFileEmailProvider
from tests.conftest import extract_latest_email_token


def _register_only(client, full_name: str, email: str, password: str = "StrongPass123!"):
    res = client.post(
        "/api/v1/auth/register",
        json={"fullName": full_name, "email": email, "password": password},
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_email_verification_lifecycle_tokens_and_unverified_restrictions(
    client, db_session_factory
):
    reg = _register_only(client, "Verify User", "verify_flow@example.com")
    user_id = reg["user"]["id"]
    assert reg["user"]["isVerified"] is False
    assert reg["user"]["memberId"] is None

    # Unverified user cannot log in or access protected routes (even with a forged/minted JWT)
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "verify_flow@example.com", "password": "StrongPass123!"},
        ).status_code
        == 403
    )
    unverified_jwt, _ = create_access_token(
        subject=user_id, email="verify_flow@example.com", member_id=None
    )
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {unverified_jwt}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/workspaces",
            headers={"Authorization": f"Bearer {unverified_jwt}"},
        ).status_code
        == 403
    )

    # Invalid verification token rejected
    assert (
        client.post("/api/v1/auth/verify-email", json={"token": "not-a-real-token"}).status_code
        == 400
    )

    # Raw token is never stored plaintext in DB
    first_token = extract_latest_email_token(client, "verify_flow@example.com")
    with db_session_factory() as db:
        row = db.query(EmailVerificationToken).filter(
            EmailVerificationToken.user_id == user_id
        ).one()
        assert row.token_hash == hash_token(first_token)
        assert row.token_hash != first_token
        assert row.used_at is None

    # Expired token rejected cleanly
    with db_session_factory() as db:
        row = db.query(EmailVerificationToken).filter(
            EmailVerificationToken.user_id == user_id
        ).one()
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    expired_res = client.post("/api/v1/auth/verify-email", json={"token": first_token})
    assert expired_res.status_code == 400
    assert "expired" in expired_res.json()["detail"].lower()

    # Resend verification sends a new valid token
    resend_res = client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "verify_flow@example.com"},
    )
    assert resend_res.status_code == 200
    second_token = extract_latest_email_token(client, "verify_flow@example.com")
    assert second_token != first_token

    # Verify succeeds once, then token cannot be reused
    ok = client.post("/api/v1/auth/verify-email", json={"token": second_token})
    assert ok.status_code == 200
    assert (
        client.post("/api/v1/auth/verify-email", json={"token": second_token}).status_code == 400
    )

    # Verified user can now sign in and access protected endpoints
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "verify_flow@example.com", "password": "StrongPass123!"},
    )
    assert login.status_code == 200
    access = login.json()["accessToken"]
    assert client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {access}"}).status_code == 200


def test_resend_verification_no_enumeration_and_rate_limiting(client):
    # Generic 200 for unknown or already-verified emails
    unknown_res = client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "does_not_exist@example.com"},
    )
    assert unknown_res.status_code == 200
    assert len(client.app.state.email_provider.outbox) == 0

    _register_only(client, "Rate Verify", "rate_verify@example.com")
    client.app.state.email_provider.outbox.clear()

    # Rate limit enforcement on resend-verification (max 10 per window)
    client.app.state.auth_rate_limiter._hits.clear()
    for _ in range(10):
        resp = client.post(
            "/api/v1/auth/resend-verification",
            json={"email": "rate_verify@example.com"},
        )
        assert resp.status_code == 200
    assert len(client.app.state.email_provider.outbox) == 10

    limited = client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "rate_verify@example.com"},
    )
    assert limited.status_code == 429
    assert "retry-after" in {k.lower() for k in limited.headers.keys()}


def test_forgot_and_reset_password_session_revocation_and_rate_limits(
    client, db_session_factory
):
    _register_only(client, "Reset User", "reset_user@example.com", "InitialPass123!")
    verify_tok = extract_latest_email_token(client, "reset_user@example.com")
    assert client.post("/api/v1/auth/verify-email", json={"token": verify_tok}).status_code == 200

    # Sign in to establish an active refresh cookie session
    login1 = client.post(
        "/api/v1/auth/login",
        json={"email": "reset_user@example.com", "password": "InitialPass123!"},
    )
    assert login1.status_code == 200
    assert "refreshToken" not in login1.json()
    refresh_cookie_1 = client.cookies.get("orbitflow_refresh_token", path="/api/v1/auth")
    assert refresh_cookie_1

    # Forgot password returns identical generic 200 for nonexistent & registered emails
    client.app.state.email_provider.outbox.clear()
    missing_forgot = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "no_such_account@example.com"},
    )
    real_forgot = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "reset_user@example.com"},
    )
    assert missing_forgot.status_code == 200
    assert real_forgot.status_code == 200
    assert missing_forgot.json() == real_forgot.json()
    assert len(client.app.state.email_provider.outbox) == 1

    reset_token = extract_latest_email_token(client, "reset_user@example.com")
    with db_session_factory() as db:
        prt = db.query(PasswordResetToken).one()
        assert prt.token_hash == hash_token(reset_token)
        assert prt.token_hash != reset_token
        assert prt.used_at is None

    # Invalid reset token rejected
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": "bad-reset-token", "newPassword": "NewStrongPassword99!"},
        ).status_code
        == 400
    )

    # Expired reset token rejected
    with db_session_factory() as db:
        prt = db.query(PasswordResetToken).one()
        prt.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    expired_reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "newPassword": "NewStrongPassword99!"},
    )
    assert expired_reset.status_code == 400
    assert "expired" in expired_reset.json()["detail"].lower()

    # Request a fresh reset link and complete reset
    assert (
        client.post(
            "/api/v1/auth/forgot-password", json={"email": "reset_user@example.com"}
        ).status_code
        == 200
    )
    fresh_reset_token = extract_latest_email_token(client, "reset_user@example.com")
    reset_ok = client.post(
        "/api/v1/auth/reset-password",
        json={"token": fresh_reset_token, "newPassword": "NewStrongPassword99!"},
    )
    assert reset_ok.status_code == 200
    assert "Max-Age=0" in reset_ok.headers.get("set-cookie", "")

    # Reset token cannot be reused
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": fresh_reset_token, "newPassword": "AnotherPassword99!"},
        ).status_code
        == 400
    )

    # Old password no longer works; existing refresh session is revoked
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "reset_user@example.com", "password": "InitialPass123!"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/refresh",
            headers={
                "Origin": "http://localhost:5173",
                "X-Requested-With": "XMLHttpRequest",
                "Cookie": f"orbitflow_refresh_token={refresh_cookie_1}",
            },
        ).status_code
        == 401
    )

    # New password works and updates Argon2id hash
    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "reset_user@example.com", "password": "NewStrongPassword99!"},
    )
    assert new_login.status_code == 200
    with db_session_factory() as db:
        user = db.query(User).filter(User.email == "reset_user@example.com").one()
        assert user.password_hash.startswith("$argon2id$")

    # Rate limits on forgot-password and reset-password
    client.app.state.auth_rate_limiter._hits.clear()
    for _ in range(10):
        assert (
            client.post(
                "/api/v1/auth/forgot-password",
                json={"email": "reset_user@example.com"},
            ).status_code
            == 200
        )
    assert (
        client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "reset_user@example.com"},
        ).status_code
        == 429
    )

    for _ in range(10):
        assert (
            client.post(
                "/api/v1/auth/reset-password",
                json={"token": "invalid", "newPassword": "NewStrongPassword99!"},
            ).status_code
            == 400
        )
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": "invalid", "newPassword": "NewStrongPassword99!"},
        ).status_code
        == 429
    )


def test_cross_user_token_misuse_and_email_provider_failure(
    client, db_session_factory, tmp_path
):
    reg_a = _register_only(client, "User Alpha", "alpha_tok@example.com")
    reg_b = _register_only(client, "User Beta", "beta_tok@example.com")
    tok_a = extract_latest_email_token(client, "alpha_tok@example.com")
    tok_b = extract_latest_email_token(client, "beta_tok@example.com")

    # Verification token cannot be used on password reset endpoint
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": tok_a, "newPassword": "CrossPassword123!"},
        ).status_code
        == 400
    )

    # Verifying tok_b verifies ONLY User Beta; User Alpha remains unverified
    assert client.post("/api/v1/auth/verify-email", json={"token": tok_b}).status_code == 200
    with db_session_factory() as db:
        user_a = db.get(User, reg_a["user"]["id"])
        user_b = db.get(User, reg_b["user"]["id"])
        assert user_a.is_verified is False
        assert user_b.is_verified is True

    # Reset token for Beta cannot be used on verify-email or reset Alpha's password
    assert (
        client.post(
            "/api/v1/auth/forgot-password", json={"email": "beta_tok@example.com"}
        ).status_code
        == 200
    )
    reset_b = extract_latest_email_token(client, "beta_tok@example.com")
    assert client.post("/api/v1/auth/verify-email", json={"token": reset_b}).status_code == 400
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_b, "newPassword": "ChangedBeta123!"},
        ).status_code
        == 200
    )
    # Alpha's verification token still untouched; Alpha still cannot log in with ChangedBeta123!
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "alpha_tok@example.com", "password": "ChangedBeta123!"},
        ).status_code
        == 401
    )

    # LocalFileEmailProvider writes structured dev email without raising
    local_dir = tmp_path / "dev_emails"
    local_provider = LocalFileEmailProvider(str(local_dir))
    from app.services import EmailService

    EmailService(local_provider).send_verification_email(
        to_email="local@example.com",
        full_name="Local Tester",
        verify_url="http://localhost:5173/verify-email?token=abc",
        expires_hours=24,
    )
    files = list(local_dir.glob("*.json"))
    assert len(files) == 1
    assert json.loads(files[0].read_text(encoding="utf-8"))["to"] == "local@example.com"

    # Provider failure during register rolls back user cleanly and returns 503
    class _FailingProvider:
        def send(self, _message):
            raise EmailDeliveryError("Email provider unreachable")

    client.app.state.email_provider = _FailingProvider()
    fail_reg = client.post(
        "/api/v1/auth/register",
        json={
            "fullName": "Fail Email",
            "email": "fail_email@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert fail_reg.status_code == 503
    with db_session_factory() as db:
        assert db.query(User).filter(User.email == "fail_email@example.com").first() is None

    # Provider failure during resend-verification keeps generic 200 (no enumeration oracle)
    fail_resend = client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "alpha_tok@example.com"},
    )
    assert fail_resend.status_code == 200

    # Provider failure during forgot-password still returns generic 200 (no account oracle)
    fail_forgot = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "beta_tok@example.com"},
    )
    assert fail_forgot.status_code == 200


def test_alembic_migration_backfills_existing_users_and_proxy_rate_limit(
    tmp_path, monkeypatch
):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from starlette.requests import Request
    from fastapi import HTTPException
    from app.core.config import get_settings
    from app.core.rate_limit import SlidingWindowRateLimiter

    # Verify proxy-trusted rate limiter uses rightmost X-Forwarded-For hop (resists client spoofed prefixes)
    limiter = SlidingWindowRateLimiter(
        max_requests=2, window_seconds=60, trust_proxy_headers=True
    )

    def _make_req(xff: str) -> Request:
        return Request(
            {
                "type": "http",
                "method": "POST",
                "path": "/api/v1/auth/login",
                "headers": [(b"x-forwarded-for", xff.encode("latin-1"))],
            }
        )

    limiter.check(_make_req("10.0.0.1, 198.51.100.77"), "login")
    limiter.check(_make_req("10.0.0.2, 198.51.100.77"), "login")
    try:
        limiter.check(_make_req("10.0.0.3, 198.51.100.77"), "login")
        raise AssertionError("Expected rate limit 429")
    except HTTPException as exc:
        assert exc.status_code == 429

    # Verify Alembic upgrade from b9ed59be1de3 -> 33ad0be21921 preserves/verifies existing users
    mig_db = tmp_path / "migration_backfill.db"
    db_url = f"sqlite:///{mig_db.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()
    try:
        eng = create_engine(db_url, future=True)
        with eng.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE members ("
                    "id VARCHAR(64) PRIMARY KEY, "
                    "name VARCHAR(120) NOT NULL, "
                    "initials VARCHAR(8) NOT NULL, "
                    "email VARCHAR(255) NOT NULL UNIQUE, "
                    "role VARCHAR(80) NOT NULL, "
                    "palette_index INTEGER NOT NULL DEFAULT 0)"
                )
            )
            conn.execute(
                text(
                    "CREATE TABLE users ("
                    "id VARCHAR(64) PRIMARY KEY, "
                    "email VARCHAR(255) NOT NULL UNIQUE, "
                    "full_name VARCHAR(120) NOT NULL, "
                    "password_hash VARCHAR(255) NOT NULL, "
                    "is_active BOOLEAN NOT NULL DEFAULT 1, "
                    "member_id VARCHAR(64) UNIQUE REFERENCES members(id) ON DELETE SET NULL, "
                    "created_at DATETIME NOT NULL, "
                    "updated_at DATETIME NOT NULL)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO members (id, name, initials, email, role, palette_index) "
                    "VALUES ('m-legacy', 'Legacy User', 'LU', 'legacy@orbitflow.com', 'Owner', 0)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO users (id, email, full_name, password_hash, is_active, member_id, created_at, updated_at) "
                    "VALUES ('usr-legacy', 'legacy@orbitflow.com', 'Legacy User', 'hash', 1, 'm-legacy', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                )
            )
        eng.dispose()

        alembic_cfg = Config("alembic.ini")
        command.stamp(alembic_cfg, "b9ed59be1de3")
        command.upgrade(alembic_cfg, "33ad0be21921")
        eng2 = create_engine(db_url, future=True)
        with eng2.connect() as conn:
            row = conn.execute(
                text("SELECT is_verified, verified_at FROM users WHERE id = 'usr-legacy'")
            ).one()
            assert bool(row[0]) is True
            assert row[1] is not None
        eng2.dispose()
    finally:
        get_settings.cache_clear()


def test_resend_provider_mocked_sdk_delivery_and_edge_cases(
    db_session_factory, monkeypatch
):
    import re
    from fastapi.testclient import TestClient
    import pytest
    import resend
    from resend.exceptions import ResendError
    from app.core.config import get_settings
    from app.core.database import get_db
    from app.main import create_app
    from app.services import EmailMessage, ResendEmailProvider, build_email_provider

    sent_calls: list[dict] = []

    def _fake_resend_send(params, options=None):
        sent_calls.append({"api_key": resend.api_key, "params": dict(params)})
        return {"id": f"re_msg_{len(sent_calls)}"}

    monkeypatch.setattr(resend.Emails, "send", _fake_resend_send)

    # Misconfigured Resend provider fails cleanly without invoking SDK
    unconfigured = ResendEmailProvider(
        Settings(
            app_env="development",
            email_provider="resend",
            resend_api_key="",
            email_from="no-reply@orbitflow.example.com",
        )
    )
    with pytest.raises(EmailDeliveryError):
        unconfigured.send(
            EmailMessage(
                to="user@example.com",
                subject="Test",
                text_body="Hello",
                html_body="<p>Hello</p>",
            )
        )
    assert sent_calls == []

    monkeypatch.setenv("FRONTEND_BASE_URL", "https://app.orbitflow.example.com")
    get_settings.cache_clear()
    try:
        resend_settings = Settings(
            app_env="development",
            email_provider="resend",
            resend_api_key="re_mock_sdk_key_123456",
            email_from="no-reply@orbitflow.example.com",
            email_from_name="Orbit Flow",
            frontend_base_url="https://app.orbitflow.example.com",
        )
        provider = build_email_provider(resend_settings)
        assert isinstance(provider, ResendEmailProvider)

        resend_app = create_app(init_db_on_startup=False)
        resend_app.state.email_provider = provider

        def override_get_db():
            db = db_session_factory()
            try:
                yield db
            finally:
                db.close()

        resend_app.dependency_overrides[get_db] = override_get_db
        with TestClient(resend_app) as resend_client:
            # 1. Invalid email rejected before sending any Resend API call
            assert (
                resend_client.post(
                    "/api/v1/auth/register",
                    json={
                        "fullName": "Bad Email",
                        "email": "not-an-email",
                        "password": "StrongPassword123!",
                    },
                ).status_code
                == 422
            )
            assert sent_calls == []

            # 2. Registration sends verification email via mocked Resend HTTPS SDK
            reg = resend_client.post(
                "/api/v1/auth/register",
                json={
                    "fullName": "Resend Verifier",
                    "email": "resend_user@example.com",
                    "password": "StrongPassword123!",
                },
            )
            assert reg.status_code == 201
            assert len(sent_calls) == 1
            verify_call = sent_calls[0]
            assert verify_call["api_key"] == "re_mock_sdk_key_123456"
            verify_params = verify_call["params"]
            assert verify_params["from"] == "Orbit Flow <no-reply@orbitflow.example.com>"
            assert verify_params["to"] == ["resend_user@example.com"]
            assert verify_params["subject"] == "Verify your Orbit Flow email address"
            assert "https://app.orbitflow.example.com/verify-email?token=" in verify_params["text"]
            assert "Verify Email Address" in verify_params["html"]
            verify_match = re.search(r"/verify-email\?token=([A-Za-z0-9_-]+)", verify_params["text"])
            assert verify_match is not None
            verify_token = verify_match.group(1)

            # 3. Invalid token rejected; valid verification works; reuse rejected
            assert (
                resend_client.post(
                    "/api/v1/auth/verify-email",
                    json={"token": "invalid-token-value-123456"},
                ).status_code
                == 400
            )
            assert (
                resend_client.post(
                    "/api/v1/auth/verify-email",
                    json={"token": verify_token},
                ).status_code
                == 200
            )
            assert (
                resend_client.post(
                    "/api/v1/auth/verify-email",
                    json={"token": verify_token},
                ).status_code
                == 400
            )

            # 4. Forgot password for unknown email returns 200 without invoking Resend SDK
            assert (
                resend_client.post(
                    "/api/v1/auth/forgot-password",
                    json={"email": "unknown_user@example.com"},
                ).status_code
                == 200
            )
            assert len(sent_calls) == 1

            # 5. Forgot password sends reset link via Resend SDK; reset revokes old pass & blocks reuse
            assert (
                resend_client.post(
                    "/api/v1/auth/forgot-password",
                    json={"email": "resend_user@example.com"},
                ).status_code
                == 200
            )
            assert len(sent_calls) == 2
            reset_params = sent_calls[1]["params"]
            assert reset_params["to"] == ["resend_user@example.com"]
            assert reset_params["subject"] == "Reset your Orbit Flow password"
            assert "https://app.orbitflow.example.com/reset-password?token=" in reset_params["text"]
            assert "Reset Password" in reset_params["html"]
            reset_match = re.search(r"/reset-password\?token=([A-Za-z0-9_-]+)", reset_params["text"])
            assert reset_match is not None
            reset_token = reset_match.group(1)

            assert (
                resend_client.post(
                    "/api/v1/auth/reset-password",
                    json={"token": reset_token, "newPassword": "UpdatedPassword123!"},
                ).status_code
                == 200
            )
            assert (
                resend_client.post(
                    "/api/v1/auth/reset-password",
                    json={"token": reset_token, "newPassword": "AnotherPassword123!"},
                ).status_code
                == 400
            )
            assert (
                resend_client.post(
                    "/api/v1/auth/login",
                    json={"email": "resend_user@example.com", "password": "StrongPassword123!"},
                ).status_code
                == 401
            )
            assert (
                resend_client.post(
                    "/api/v1/auth/login",
                    json={"email": "resend_user@example.com", "password": "UpdatedPassword123!"},
                ).status_code
                == 200
            )

            # 6. ResendError maps to EmailDeliveryError -> 503 + rollback on register, generic 200 on forgot
            def _failing_resend_send(params, options=None):
                raise ResendError(
                    code=429,
                    error_type="rate_limit_exceeded",
                    message="Too many requests",
                    suggested_action="Retry after cooldown",
                )

            monkeypatch.setattr(resend.Emails, "send", _failing_resend_send)
            fail_reg = resend_client.post(
                "/api/v1/auth/register",
                json={
                    "fullName": "Resend Outage",
                    "email": "resend_outage@example.com",
                    "password": "StrongPassword123!",
                },
            )
            assert fail_reg.status_code == 503
            with db_session_factory() as db:
                assert db.query(User).filter(User.email == "resend_outage@example.com").first() is None

            assert (
                resend_client.post(
                    "/api/v1/auth/forgot-password",
                    json={"email": "resend_user@example.com"},
                ).status_code
                == 200
            )
    finally:
        get_settings.cache_clear()
