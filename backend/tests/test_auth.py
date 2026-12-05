from datetime import datetime, timedelta, timezone
import re

import pytest

from app.core.config import Settings
from app.core.security import create_access_token, hash_token
from app.models import EmailVerificationToken, RefreshToken, User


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
    assert login.json()["accessToken"]
    assert login.json()["refreshToken"]
    assert login.json()["user"]["isVerified"] is True
    assert login.json()["user"]["memberId"] is not None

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
    assert login_data["refreshToken"]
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
    reg = _register_verify_login(client, "Dev Nair", "dev@orbitflow.com", "DevPassword123!")

    first_refresh = reg["refreshToken"]

    # Refresh rotates token pair
    refreshed = client.post("/api/v1/auth/refresh", json={"refreshToken": first_refresh})
    assert refreshed.status_code == 200
    new_data = refreshed.json()
    second_refresh = new_data["refreshToken"]
    assert second_refresh != first_refresh

    # Reusing already-rotated refresh token fails AND revokes active tokens for user
    replay = client.post("/api/v1/auth/refresh", json={"refreshToken": first_refresh})
    assert replay.status_code == 401
    assert replay.json() == {"detail": "Refresh token has been revoked."}

    second_after_replay = client.post(
        "/api/v1/auth/refresh", json={"refreshToken": second_refresh}
    )
    assert second_after_replay.status_code == 401

    # Fresh login -> logout revokes refresh token
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "dev@orbitflow.com", "password": "DevPassword123!"},
    ).json()
    logout_res = client.post(
        "/api/v1/auth/logout", json={"refreshToken": login["refreshToken"]}
    )
    assert logout_res.status_code == 200
    assert logout_res.json() == {"detail": "Logged out successfully."}

    # Using logged-out refresh token fails -> 401
    after_logout = client.post(
        "/api/v1/auth/refresh", json={"refreshToken": login["refreshToken"]}
    )
    assert after_logout.status_code == 401
    assert after_logout.json() == {"detail": "Refresh token has been revoked."}

    # Logout with unknown token -> 401
    assert (
        client.post("/api/v1/auth/logout", json={"refreshToken": "unknown-token"}).status_code
        == 401
    )

    # Expired refresh token -> 401
    login2 = client.post(
        "/api/v1/auth/login",
        json={"email": "dev@orbitflow.com", "password": "DevPassword123!"},
    ).json()
    with db_session_factory() as db:
        token_row = db.query(RefreshToken).filter(
            RefreshToken.token_hash == hash_token(login2["refreshToken"])
        ).one()
        token_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()

    expired_refresh = client.post(
        "/api/v1/auth/refresh", json={"refreshToken": login2["refreshToken"]}
    )
    assert expired_refresh.status_code == 401
    assert expired_refresh.json() == {"detail": "Refresh token has expired."}


def test_user_multi_workspace_membership_and_member_deletion_isolation(
    client, db_session_factory, auth_headers_factory
):
    owner_h = auth_headers_factory("tanushri@orbitflow.com", "Tanushri Sapate")
    reg = _register_verify_login(client, "Elena Roy", "elena@orbitflow.com", "ElenaPassword123!")
    member_id = reg["user"]["memberId"]

    # User's member profile can belong to multiple workspaces
    for ws_id in ("ws-product", "ws-ai"):
        ws = client.get(f"/api/v1/workspaces/{ws_id}", headers=owner_h).json()
        updated = client.patch(
            f"/api/v1/workspaces/{ws_id}",
            json={"memberIds": [*ws["memberIds"], member_id]},
            headers=owner_h,
        )
        assert updated.status_code == 200
        assert member_id in updated.json()["memberIds"]

    # Deleting the Member sets User.member_id to NULL without deleting User identity
    assert client.delete(f"/api/v1/members/{member_id}", headers=owner_h).status_code == 204
    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {reg['accessToken']}"},
    )
    assert me.status_code == 200
    assert me.json()["memberId"] is None
    # Unlinked User identity cannot access workspace resources -> 403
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
    set_cookie = login_res.headers.get("set-cookie", "")
    assert "orbitflow_refresh_token=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "Path=/api/v1/auth" in set_cookie
    assert "SameSite=lax" in set_cookie

    # Refresh using HttpOnly cookie only (no JSON body)
    refreshed = client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200
    assert "orbitflow_refresh_token=" in refreshed.headers.get("set-cookie", "")

    # Logout using HttpOnly cookie only (no JSON body) clears cookie
    logged_out = client.post("/api/v1/auth/logout")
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


