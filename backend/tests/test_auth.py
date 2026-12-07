from datetime import datetime, timedelta, timezone
import re

import pytest

from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_token
from app.models import EmailVerificationToken, RefreshToken, User


CSRF_HEADERS = {
    "Origin": "http://localhost:5173",
    "X-Requested-With": "XMLHttpRequest",
}


def _extract_token(client, email: str) -> str:
    matches = [m for m in client.app.state.email_provider.outbox if m.to.lower() == email.lower()]
    assert matches, f"Expected email for {email}"
    match = re.search(r"token=([A-Za-z0-9_\-]+)", matches[-1].text_body)
    assert match is not None
    return match.group(1)


def _register_verify_login(client, full_name: str, email: str, password: str) -> dict:
    reg = client.post(
        "/api/v1/auth/register",
        json={"fullName": full_name, "email": email, "password": password},
    )
    assert reg.status_code == 201, reg.text
    token = _extract_token(client, email)
    ver = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert ver.status_code == 200, ver.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return login.json()


def test_register_creates_user_member_and_rejects_duplicates(client, db_session_factory):
    # Register new user -> starts unverified with no active session or member access
    res = client.post(
        "/api/v1/auth/register",
        json={
            "fullName": "Alice Verma",
            "email": "alice@orbitflow.com",
            "password": "StrongPassword123!",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["verificationRequired"] is True
    assert data["email"] == "alice@orbitflow.com"
    assert "accessToken" not in data
    assert "refreshToken" not in data
    assert data["user"]["email"] == "alice@orbitflow.com"
    assert data["user"]["fullName"] == "Alice Verma"
    assert data["user"]["isActive"] is True
    assert data["user"]["isVerified"] is False
    assert data["user"]["memberId"] is None

    # Password stored as Argon2id hash and verification token stored only as SHA-256 hash
    raw_token = _extract_token(client, "alice@orbitflow.com")
    with db_session_factory() as db:
        stored_user = db.get(User, data["user"]["id"])
        assert stored_user is not None
        assert stored_user.password_hash.startswith("$argon2id$")
        assert "StrongPassword123!" not in stored_user.password_hash
        token_row = db.query(EmailVerificationToken).filter(
            EmailVerificationToken.user_id == stored_user.id
        ).one()
        assert token_row.token_hash == hash_token(raw_token)
        assert token_row.token_hash != raw_token

    # Unverified account cannot sign in
    unverified_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@orbitflow.com", "password": "StrongPassword123!"},
    )
    assert unverified_login.status_code == 403

    # Verify email and sign in
    assert client.post("/api/v1/auth/verify-email", json={"token": raw_token}).status_code == 200
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@orbitflow.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    login_json = login.json()
    assert login_json["accessToken"]
    assert "refreshToken" not in login_json
    assert "refresh_token" not in login_json
    assert "orbitflow_refresh_token=" in login.headers.get("set-cookie", "")
    assert login_json["user"]["isVerified"] is True
    assert login_json["user"]["memberId"] is not None

    # Duplicate email (case-insensitive) -> 409 Conflict
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "fullName": "Alice Duplicate",
            "email": "ALICE@orbitflow.com",
            "password": "AnotherPassword123!",
        },
    )
    assert dup.status_code == 409
    assert dup.json() == {"detail": "An account with this email already exists."}

    # Registering with seeded member email links to Member m-ts ONLY AFTER email verification
    owner_reg = client.post(
        "/api/v1/auth/register",
        json={
            "fullName": "Tanushri Sapate",
            "email": "tanushri@orbitflow.com",
            "password": "OwnerPassword123!",
        },
    )
    assert owner_reg.status_code == 201
    assert owner_reg.json()["user"]["memberId"] is None
    owner_token = _extract_token(client, "tanushri@orbitflow.com")
    assert client.post("/api/v1/auth/verify-email", json={"token": owner_token}).status_code == 200
    owner_login = client.post(
        "/api/v1/auth/login",
        json={"email": "tanushri@orbitflow.com", "password": "OwnerPassword123!"},
    )
    assert owner_login.status_code == 200
    assert owner_login.json()["user"]["memberId"] == "m-ts"

    # Short/blank password fails validation -> 422
    weak = client.post(
        "/api/v1/auth/register",
        json={"fullName": "Weak Pass", "email": "weak@orbitflow.com", "password": "short"},
    )
    assert weak.status_code == 422


def test_login_invalid_credentials_and_inactive_user(client, db_session_factory):
    _register_verify_login(client, "Bob Sharma", "bob@orbitflow.com", "BobSecretPassword1!")

    # Valid login
    ok = client.post(
        "/api/v1/auth/login",
        json={"email": "BOB@orbitflow.com", "password": "BobSecretPassword1!"},
    )
    assert ok.status_code == 200
    login_data = ok.json()
    assert login_data["accessToken"]
    assert "refreshToken" not in login_data
    assert "refresh_token" not in login_data
    assert "orbitflow_refresh_token=" in ok.headers.get("set-cookie", "")
    assert login_data["user"]["email"] == "bob@orbitflow.com"

    # Wrong password -> 401
    bad_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@orbitflow.com", "password": "WrongPassword"},
    )
    assert bad_pw.status_code == 401
    assert bad_pw.json() == {"detail": "Invalid email or password."}

    # Unknown email -> 401
    bad_email = client.post(
        "/api/v1/auth/login",
        json={"email": "unknown@orbitflow.com", "password": "BobSecretPassword1!"},
    )
    assert bad_email.status_code == 401

    # Inactive user -> 403
    with db_session_factory() as db:
        user = db.get(User, login_data["user"]["id"])
        user.is_active = False
        db.commit()

    inactive = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@orbitflow.com", "password": "BobSecretPassword1!"},
    )
    assert inactive.status_code == 403
    assert inactive.json() == {"detail": "Account is inactive."}


def test_jwt_validation_current_user_and_expired_access_token(client):
    reg = _register_verify_login(client, "Carol Patel", "carol@orbitflow.com", "CarolPassword123!")

    # Missing header -> 401
    assert client.get("/api/v1/auth/me").status_code == 401

    # Tampered token -> 401
    assert (
        client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer not.a.valid.jwt"}
        ).status_code
        == 401
    )

    # Valid token -> 200 UserResponse
    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {reg['accessToken']}"},
    )
    assert me.status_code == 200
    assert me.json()["id"] == reg["user"]["id"]
    assert me.json()["email"] == "carol@orbitflow.com"

    # Expired access token -> 401
    expired_token, _ = create_access_token(
        subject=reg["user"]["id"],
        email="carol@orbitflow.com",
        member_id=reg["user"]["memberId"],
        expires_delta=timedelta(seconds=-10),
    )
    expired_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired_res.status_code == 401
    assert expired_res.json() == {"detail": "Access token has expired."}


def test_refresh_token_rotation_expiration_and_logout(client, db_session_factory):
    _register_verify_login(client, "Dev Nair", "dev@orbitflow.com", "DevPassword123!")

    first_refresh = client.cookies.get("orbitflow_refresh_token", path="/api/v1/auth")
    assert first_refresh

    # Request-body fallback is disabled: body without HttpOnly cookie must fail with 401
    client.cookies.clear()
    body_only_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refreshToken": first_refresh},
        headers=CSRF_HEADERS,
    )
    assert body_only_refresh.status_code == 401
    body_only_logout = client.post(
        "/api/v1/auth/logout",
        json={"refreshToken": first_refresh},
        headers=CSRF_HEADERS,
    )
    assert body_only_logout.status_code == 401

    # Refresh using HttpOnly cookie + trusted Origin + X-Requested-With rotates token pair and omits refreshToken from JSON
    refreshed = client.post(
        "/api/v1/auth/refresh",
        headers={**CSRF_HEADERS, "Cookie": f"orbitflow_refresh_token={first_refresh}"},
    )
    assert refreshed.status_code == 200
    new_data = refreshed.json()
    assert new_data["accessToken"]
    assert "refreshToken" not in new_data
    assert "refresh_token" not in new_data
    second_refresh = client.cookies.get("orbitflow_refresh_token", path="/api/v1/auth")
    assert second_refresh
    assert second_refresh != first_refresh

    # Reusing already-rotated refresh cookie fails AND revokes active tokens for user
    client.cookies.clear()
    replay = client.post(
        "/api/v1/auth/refresh",
        headers={**CSRF_HEADERS, "Cookie": f"orbitflow_refresh_token={first_refresh}"},
    )
    assert replay.status_code == 401
    assert replay.json() == {"detail": "Refresh token has been revoked."}

    second_after_replay = client.post(
        "/api/v1/auth/refresh",
        headers={**CSRF_HEADERS, "Cookie": f"orbitflow_refresh_token={second_refresh}"},
    )
    assert second_after_replay.status_code == 401

    # Fresh login -> logout revokes refresh cookie in DB and clears cookie
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "dev@orbitflow.com", "password": "DevPassword123!"},
    )
    assert login_res.status_code == 200
    assert "refreshToken" not in login_res.json()
    login_refresh = client.cookies.get("orbitflow_refresh_token", path="/api/v1/auth")
    assert login_refresh

    logout_res = client.post("/api/v1/auth/logout", headers=CSRF_HEADERS)
    assert logout_res.status_code == 200
    assert logout_res.json() == {"detail": "Logged out successfully."}
    assert "Max-Age=0" in logout_res.headers.get("set-cookie", "")

    with db_session_factory() as db:
        revoked_row = db.query(RefreshToken).filter(
            RefreshToken.token_hash == hash_token(login_refresh)
        ).one()
        assert revoked_row.revoked_at is not None

    # Replaying logged-out refresh cookie fails -> 401
    after_logout = client.post(
        "/api/v1/auth/refresh",
        headers={**CSRF_HEADERS, "Cookie": f"orbitflow_refresh_token={login_refresh}"},
    )
    assert after_logout.status_code == 401
    assert after_logout.json() == {"detail": "Refresh token has been revoked."}

    # Logout with unknown cookie -> 401
    assert (
        client.post(
            "/api/v1/auth/logout",
            headers={**CSRF_HEADERS, "Cookie": "orbitflow_refresh_token=unknown-token"},
        ).status_code
        == 401
    )

    # Expired refresh cookie -> 401
    client.cookies.clear()
    login2_res = client.post(
        "/api/v1/auth/login",
        json={"email": "dev@orbitflow.com", "password": "DevPassword123!"},
    )
    assert login2_res.status_code == 200
    login2_refresh = client.cookies.get("orbitflow_refresh_token", path="/api/v1/auth")
    assert login2_refresh
    with db_session_factory() as db:
        token_row = db.query(RefreshToken).filter(
            RefreshToken.token_hash == hash_token(login2_refresh)
        ).one()
        token_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()

    expired_refresh = client.post("/api/v1/auth/refresh", headers=CSRF_HEADERS)
    assert expired_refresh.status_code == 401
    assert expired_refresh.json() == {"detail": "Refresh token has expired."}


def test_user_multi_workspace_membership_and_member_deletion_isolation(
    client, db_session_factory, auth_headers_factory
):
    owner_h = auth_headers_factory("tanushri@orbitflow.com", "Tanushri Sapate")
    reg = _register_verify_login(client, "Elena Roy", "elena@orbitflow.com", "ElenaPassword123!")
    member_id = reg["user"]["memberId"]

    # User's member profile can join multiple workspaces via consent-based invitations
    for ws_id in ("ws-product", "ws-ai"):
        inv_res = client.post(
            f"/api/v1/workspaces/{ws_id}/invitations",
            json={"email": "elena@orbitflow.com", "role": "Member"},
            headers=owner_h,
        )
        assert inv_res.status_code == 202
        inv_token = _extract_token(client, "elena@orbitflow.com")
        acc_res = client.post(
            "/api/v1/workspaces/invitations/accept",
            json={"token": inv_token},
            headers={"Authorization": f"Bearer {reg['accessToken']}"},
        )
        assert acc_res.status_code == 200
        ws = client.get(f"/api/v1/workspaces/{ws_id}", headers=owner_h).json()
        assert member_id in ws["memberIds"]

    # Workspace admin cannot globally delete a User-linked Member account -> 403
    assert client.delete(f"/api/v1/members/{member_id}", headers=owner_h).status_code == 403

    # Removing Elena from one workspace keeps her global User/Member profile and other workspace intact
    assert (
        client.delete(
            f"/api/v1/workspaces/ws-product/members/{member_id}", headers=owner_h
        ).status_code
        == 204
    )
    assert client.get("/api/v1/workspaces/ws-product", headers={"Authorization": f"Bearer {reg['accessToken']}"}).status_code == 403
    assert client.get("/api/v1/workspaces/ws-ai", headers={"Authorization": f"Bearer {reg['accessToken']}"}).status_code == 200
    me_linked = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {reg['accessToken']}"},
    )
    assert me_linked.status_code == 200
    assert me_linked.json()["memberId"] == member_id

    # If User.member_id is unlinked in DB, user cannot access workspace resources -> 403
    with db_session_factory() as db:
        user = db.get(User, reg["user"]["id"])
        user.member_id = None
        db.commit()

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {reg['accessToken']}"},
    )
    assert me.status_code == 200
    assert me.json()["memberId"] is None
    assert (
        client.get(
            "/api/v1/workspaces",
            headers={"Authorization": f"Bearer {reg['accessToken']}"},
        ).status_code
        == 403
    )

    # Non-Bearer header -> 401; inactive user with previously issued JWT -> 403
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": "Basic Zm9vOmJhcg=="}).status_code
        == 401
    )
    with db_session_factory() as db:
        user = db.get(User, reg["user"]["id"])
        user.is_active = False
        db.commit()

    inactive_me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {reg['accessToken']}"},
    )
    assert inactive_me.status_code == 403


def test_httponly_cookie_lifecycle_short_ttl_prod_config_and_rate_limit(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "fullName": "Cookie User",
            "email": "cookie@orbitflow.com",
            "password": "CookiePassword123!",
        },
    )
    assert reg.status_code == 201
    token = _extract_token(client, "cookie@orbitflow.com")
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "cookie@orbitflow.com", "password": "CookiePassword123!"},
    )
    assert login_res.status_code == 200
    assert login_res.json()["expiresIn"] == 900  # 15 minutes short-lived access token
    assert "refreshToken" not in login_res.json()
    assert "refresh_token" not in login_res.json()
    set_cookie = login_res.headers.get("set-cookie", "")
    assert "orbitflow_refresh_token=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "Path=/api/v1/auth" in set_cookie
    assert "SameSite=lax" in set_cookie

    # Refresh using HttpOnly cookie only (no JSON body) and verify no refreshToken in JSON
    refreshed = client.post("/api/v1/auth/refresh", headers=CSRF_HEADERS)
    assert refreshed.status_code == 200
    assert "refreshToken" not in refreshed.json()
    assert "refresh_token" not in refreshed.json()
    assert "orbitflow_refresh_token=" in refreshed.headers.get("set-cookie", "")

    # Logout using HttpOnly cookie only (no JSON body) clears cookie
    logged_out = client.post("/api/v1/auth/logout", headers=CSRF_HEADERS)
    assert logged_out.status_code == 200
    assert "Max-Age=0" in logged_out.headers.get("set-cookie", "")

    # Production config rejects weak SECRET_KEY and wildcard CORS_ORIGINS
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(
            app_env="production",
            secret_key="replace-with-a-long-random-secret",
            cors_origins="https://app.orbitflow.com",
            frontend_base_url="https://app.orbitflow.com",
            auto_seed_demo=False,
            email_provider="resend",
            resend_api_key="re_test_prod_key_123456",
            email_from="no-reply@orbitflow.com",
        )
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(
            app_env="production",
            secret_key="a" * 40,
            cors_origins="*",
            frontend_base_url="https://app.orbitflow.com",
            auto_seed_demo=False,
            email_provider="resend",
            resend_api_key="re_test_prod_key_123456",
            email_from="no-reply@orbitflow.com",
        )

    # Login rate limiting returns 429 + Retry-After after max requests (reset counter from first login)
    client.app.state.auth_rate_limiter._hits.clear()
    for _ in range(10):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "cookie@orbitflow.com", "password": "WrongPassword"},
        )
        assert resp.status_code == 401

    limited = client.post(
        "/api/v1/auth/login",
        json={"email": "cookie@orbitflow.com", "password": "WrongPassword"},
    )
    assert limited.status_code == 429
    assert "retry-after" in {k.lower() for k in limited.headers.keys()}


def test_csrf_protection_on_refresh_and_logout(client):
    _register_verify_login(client, "CSRF User", "csrf@orbitflow.com", "CsrfPassword123!")

    # Missing Origin -> 403 on both refresh and logout (even with X-Requested-With)
    for endpoint in ("/api/v1/auth/refresh", "/api/v1/auth/logout"):
        missing_origin = client.post(
            endpoint, headers={"X-Requested-With": "XMLHttpRequest"}
        )
        assert missing_origin.status_code == 403

    # Untrusted Origin -> 403 on both refresh and logout
    for endpoint in ("/api/v1/auth/refresh", "/api/v1/auth/logout"):
        evil_origin = client.post(
            endpoint,
            headers={
                "Origin": "https://evil.example",
                "X-Requested-With": "XMLHttpRequest",
            },
        )
        assert evil_origin.status_code == 403

    # Missing or invalid X-Requested-With -> 403 even with trusted Origin
    for endpoint in ("/api/v1/auth/refresh", "/api/v1/auth/logout"):
        missing_xrw = client.post(
            endpoint, headers={"Origin": "http://localhost:5173"}
        )
        assert missing_xrw.status_code == 403
        invalid_xrw = client.post(
            endpoint,
            headers={
                "Origin": "http://localhost:5173",
                "X-Requested-With": "fetch",
            },
        )
        assert invalid_xrw.status_code == 403

    # Cookie must still be intact and valid after rejected CSRF attempts
    ok_refresh = client.post("/api/v1/auth/refresh", headers=CSRF_HEADERS)
    assert ok_refresh.status_code == 200
    assert ok_refresh.json()["accessToken"]

    ok_logout = client.post("/api/v1/auth/logout", headers=CSRF_HEADERS)
    assert ok_logout.status_code == 200

    # Logout rate limit protection (429 + Retry-After after 10 attempts)
    client.app.state.auth_rate_limiter._hits.clear()
    for _ in range(10):
        resp = client.post(
            "/api/v1/auth/logout",
            headers={**CSRF_HEADERS, "Cookie": "orbitflow_refresh_token=unknown-token"},
        )
        assert resp.status_code == 401
    limited_logout = client.post(
        "/api/v1/auth/logout",
        headers={**CSRF_HEADERS, "Cookie": "orbitflow_refresh_token=unknown-token"},
    )
    assert limited_logout.status_code == 429
    assert "retry-after" in {k.lower() for k in limited_logout.headers.keys()}


def test_require_email_verification_setting_defaults_and_optional_auto_login(
    client, db_session_factory, monkeypatch
):
    # Default setting safely requires email verification.
    assert Settings().require_email_verification is True

    # 1. Default mode (REQUIRE_EMAIL_VERIFICATION=true): sends verification email and does not issue tokens.
    unverified_email = "existing_unverified@orbitflow.com"
    default_reg = client.post(
        "/api/v1/auth/register",
        json={
            "fullName": "Pending User",
            "email": unverified_email,
            "password": "PendingPassword123!",
        },
    )
    assert default_reg.status_code == 201, default_reg.text
    default_body = default_reg.json()
    assert default_body["verificationRequired"] is True
    assert default_body["user"]["isVerified"] is False
    assert default_body["user"]["memberId"] is None
    assert "accessToken" not in default_body
    assert "refreshToken" not in default_body
    assert "orbitflow_refresh_token" not in default_reg.cookies
    assert any(
        m.to.lower() == unverified_email
        for m in client.app.state.email_provider.outbox
    )

    # 2. Explicitly disabled mode (REQUIRE_EMAIL_VERIFICATION=false):
    #    auto-verifies new users, skips sending verification emails, creates session + HttpOnly cookie.
    client.app.state.email_provider.outbox.clear()
    monkeypatch.setenv("REQUIRE_EMAIL_VERIFICATION", "false")
    get_settings.cache_clear()
    try:
        assert get_settings().require_email_verification is False

        instant_email = "instant_friend@orbitflow.com"
        instant_reg = client.post(
            "/api/v1/auth/register",
            json={
                "fullName": "Instant Friend",
                "email": instant_email,
                "password": "InstantPassword123!",
            },
        )
        assert instant_reg.status_code == 201, instant_reg.text
        data = instant_reg.json()

        assert data["verificationRequired"] is False
        assert data["tokenType"] == "bearer"
        assert isinstance(data["accessToken"], str) and len(data["accessToken"]) > 20
        assert "refreshToken" not in data
        assert data["user"]["email"] == instant_email
        assert data["user"]["fullName"] == "Instant Friend"
        assert data["user"]["isVerified"] is True
        assert data["user"]["verifiedAt"] is not None
        assert data["user"]["memberId"] is not None

        # No verification email was sent.
        assert len(client.app.state.email_provider.outbox) == 0

        # Refresh token is stored exclusively in an HttpOnly cookie.
        set_cookie_header = instant_reg.headers.get("set-cookie", "").lower()
        assert "orbitflow_refresh_token=" in set_cookie_header
        assert "httponly" in set_cookie_header
        assert client.cookies.get("orbitflow_refresh_token")

        # Existing unverified user created prior to disabling remains unaffected and unverified.
        with db_session_factory() as db:
            pending_user = (
                db.query(User).filter(User.email == unverified_email).one()
            )
            assert pending_user.is_verified is False
        pending_login = client.post(
            "/api/v1/auth/login",
            json={
                "email": unverified_email,
                "password": "PendingPassword123!",
            },
        )
        assert pending_login.status_code == 403

        # Newly auto-verified user can immediately access protected APIs with the returned access token.
        headers = {"Authorization": f"Bearer {data['accessToken']}"}
        me_res = client.get("/api/v1/auth/me", headers=headers)
        assert me_res.status_code == 200
        assert me_res.json()["email"] == instant_email
        assert client.get("/api/v1/workspaces", headers=headers).status_code == 200

        # Session refresh, logout, and subsequent login continue working normally.
        refresh_res = client.post("/api/v1/auth/refresh", headers=CSRF_HEADERS)
        assert refresh_res.status_code == 200
        assert "refreshToken" not in refresh_res.json()
        assert refresh_res.json()["accessToken"]

        logout_res = client.post("/api/v1/auth/logout", headers=CSRF_HEADERS)
        assert logout_res.status_code == 200

        login_res = client.post(
            "/api/v1/auth/login",
            json={
                "email": instant_email,
                "password": "InstantPassword123!",
            },
        )
        assert login_res.status_code == 200
        assert login_res.json()["user"]["isVerified"] is True
        assert "refreshToken" not in login_res.json()

        # Duplicate email still returns 409 and rate limiting remains enforced when verification is disabled.
        dup_res = client.post(
            "/api/v1/auth/register",
            json={
                "fullName": "Duplicate Friend",
                "email": instant_email,
                "password": "InstantPassword123!",
            },
        )
        assert dup_res.status_code == 409

        client.app.state.auth_rate_limiter._hits.clear()
        for idx in range(10):
            resp = client.post(
                "/api/v1/auth/register",
                json={
                    "fullName": f"Rate Friend {idx}",
                    "email": f"rate_friend_{idx}@orbitflow.com",
                    "password": "InstantPassword123!",
                },
            )
            assert resp.status_code == 201
        limited_reg = client.post(
            "/api/v1/auth/register",
            json={
                "fullName": "Rate Friend 10",
                "email": "rate_friend_10@orbitflow.com",
                "password": "InstantPassword123!",
            },
        )
        assert limited_reg.status_code == 429
        assert "retry-after" in {k.lower() for k in limited_reg.headers.keys()}
    finally:
        monkeypatch.delenv("REQUIRE_EMAIL_VERIFICATION", raising=False)
        get_settings.cache_clear()



