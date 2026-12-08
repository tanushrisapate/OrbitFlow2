from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
import jwt as pyjwt
import pytest

from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError, UnauthorizedError
from app.core.security import hash_password
from app.models import Member, User
from app.services.google_auth import GoogleIdentity, verify_google_id_token

TEST_GOOGLE_CLIENT_ID = "1234567890-orbitflowtest.apps.googleusercontent.com"


def _generate_rsa_cert_and_key() -> tuple[rsa.RSAPrivateKey, str]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "accounts.google.com")]
    )
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=1))
        .sign(private_key, hashes.SHA256())
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode("ascii")
    return private_key, cert_pem


def _sign_google_jwt(
    private_key: rsa.RSAPrivateKey,
    *,
    kid: str = "test-kid-1",
    claims_override: dict | None = None,
) -> str:
    now = int(datetime.now(timezone.utc).timestamp())
    claims = {
        "iss": "https://accounts.google.com",
        "aud": TEST_GOOGLE_CLIENT_ID,
        "sub": "google-sub-1001",
        "email": "guser@orbitflow.com",
        "email_verified": True,
        "name": "Google User",
        "iat": now,
        "exp": now + 3600,
    }
    if claims_override:
        claims.update(claims_override)
    return pyjwt.encode(
        claims,
        private_key,
        algorithm="RS256",
        headers={"kid": kid},
    )


def test_verify_google_id_token_cryptographic_claims(monkeypatch):
    private_key, cert_pem = _generate_rsa_cert_and_key()
    other_key, _ = _generate_rsa_cert_and_key()

    monkeypatch.setenv("GOOGLE_CLIENT_ID", TEST_GOOGLE_CLIENT_ID)
    get_settings.cache_clear()
    monkeypatch.setattr(
        "google.oauth2.id_token._fetch_certs",
        lambda request, certs_url: {"test-kid-1": cert_pem},
    )

    try:
        # 1. Valid signed token passes
        valid_token = _sign_google_jwt(private_key)
        identity = verify_google_id_token(valid_token)
        assert identity == GoogleIdentity(
            sub="google-sub-1001",
            email="guser@orbitflow.com",
            full_name="Google User",
            email_verified=True,
        )

        # 2. accounts.google.com issuer also accepted
        alt_iss_token = _sign_google_jwt(
            private_key, claims_override={"iss": "accounts.google.com"}
        )
        assert verify_google_id_token(alt_iss_token).sub == "google-sub-1001"

        # 3. Unverified Google email rejected
        unverified_token = _sign_google_jwt(
            private_key, claims_override={"email_verified": False}
        )
        with pytest.raises(UnauthorizedError, match="verified"):
            verify_google_id_token(unverified_token)

        # 4. Expired token rejected
        past = int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp())
        expired_token = _sign_google_jwt(
            private_key, claims_override={"iat": past - 3600, "exp": past}
        )
        with pytest.raises(UnauthorizedError):
            verify_google_id_token(expired_token)

        # 5. Wrong audience rejected
        wrong_aud_token = _sign_google_jwt(
            private_key, claims_override={"aud": "other-client.apps.googleusercontent.com"}
        )
        with pytest.raises(UnauthorizedError):
            verify_google_id_token(wrong_aud_token)

        # 6. Wrong issuer rejected
        wrong_iss_token = _sign_google_jwt(
            private_key, claims_override={"iss": "https://evil.example.com"}
        )
        with pytest.raises(UnauthorizedError):
            verify_google_id_token(wrong_iss_token)

        # 7. Invalid signature rejected
        bad_sig_token = _sign_google_jwt(other_key)
        with pytest.raises(UnauthorizedError):
            verify_google_id_token(bad_sig_token)

        # 8. Missing GOOGLE_CLIENT_ID -> 503
        monkeypatch.setenv("GOOGLE_CLIENT_ID", "")
        get_settings.cache_clear()
        with pytest.raises(ServiceUnavailableError):
            verify_google_id_token(valid_token)
    finally:
        monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
        get_settings.cache_clear()


def test_google_login_auto_creates_user_and_logs_in_subsequent_session(
    client, db_session_factory
):
    claims_by_token = {
        "tok-first": GoogleIdentity(
            sub="sub-google-first-1",
            email="First.Google@Example.COM",
            full_name="Priya Nair",
            email_verified=True,
        ),
        "tok-second": GoogleIdentity(
            sub="sub-google-first-1",
            email="first.google@example.com",
            full_name="Priya Nair Updated",
            email_verified=True,
        ),
    }

    def fake_verifier(raw_token: str) -> GoogleIdentity:
        if raw_token not in claims_by_token:
            raise UnauthorizedError("Invalid or expired Google credential.")
        return claims_by_token[raw_token]

    client.app.state.google_token_verifier = fake_verifier

    # First Google sign-in creates User + linked Member and returns OrbitFlow JWT + refresh cookie
    res = client.post("/api/v1/auth/google", json={"idToken": "tok-first"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["accessToken"]
    assert body["tokenType"] == "bearer"
    assert "refreshToken" not in body
    assert "orbitflow_refresh_token=" in res.headers.get("set-cookie", "")
    assert body["user"]["email"] == "first.google@example.com"
    assert body["user"]["fullName"] == "Priya Nair"
    assert body["user"]["isVerified"] is True
    assert body["user"]["memberId"] is not None

    created_user_id = body["user"]["id"]
    created_member_id = body["user"]["memberId"]

    with db_session_factory() as db:
        db_user = db.get(User, created_user_id)
        assert db_user is not None
        assert db_user.google_sub == "sub-google-first-1"
        assert db_user.password_hash is None
        assert db.get(Member, created_member_id) is not None

    # Issued token grants full access to authenticated routes
    headers = {"Authorization": f"Bearer {body['accessToken']}"}
    assert client.get("/api/v1/auth/me", headers=headers).json()["id"] == created_user_id
    assert client.get("/api/v1/workspaces", headers=headers).status_code == 200
    assert client.get("/api/v1/activities", headers=headers).status_code == 200

    # Refresh rotation works seamlessly
    refresh_res = client.post(
        "/api/v1/auth/refresh",
        headers={
            "Origin": "http://localhost:5173",
            "X-Requested-With": "XMLHttpRequest",
        },
    )
    assert refresh_res.status_code == 200

    # Google-only account cannot log in via password form (returns 401 cleanly)
    pwd_res = client.post(
        "/api/v1/auth/login",
        json={"email": "first.google@example.com", "password": "AnyPassword123!"},
    )
    assert pwd_res.status_code == 401

    # Subsequent Google login reuses existing User + Member by stable sub
    second_res = client.post("/api/v1/auth/google", json={"idToken": "tok-second"})
    assert second_res.status_code == 200
    second_body = second_res.json()
    assert second_body["user"]["id"] == created_user_id
    assert second_body["user"]["memberId"] == created_member_id


def test_google_login_links_existing_password_account_and_rejects_conflicts(
    client, db_session_factory
):
    # Register existing email/password account and create a workspace
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "fullName": "Karan Mehta",
            "email": "karan@orbitflow.com",
            "password": "KaranPassword123!",
        },
    )
    assert reg.status_code == 201
    orig_user = reg.json()["user"]
    orig_headers = {"Authorization": f"Bearer {reg.json()['accessToken']}"}

    ws = client.post(
        "/api/v1/workspaces",
        json={"name": "Karan Workspace"},
        headers=orig_headers,
    )
    assert ws.status_code == 201

    def fake_verifier(raw_token: str) -> GoogleIdentity:
        if raw_token == "tok-karan-google":
            return GoogleIdentity(
                sub="sub-karan-999",
                email="karan@orbitflow.com",
                full_name="Karan Mehta",
                email_verified=True,
            )
        if raw_token == "tok-different-sub-same-email":
            return GoogleIdentity(
                sub="sub-hijack-888",
                email="karan@orbitflow.com",
                full_name="Different Google",
                email_verified=True,
            )
        raise UnauthorizedError("Invalid or expired Google credential.")

    client.app.state.google_token_verifier = fake_verifier

    # Sign in with Google using matching verified email -> securely links google_sub
    g_res = client.post("/api/v1/auth/google", json={"idToken": "tok-karan-google"})
    assert g_res.status_code == 200, g_res.text
    g_body = g_res.json()
    assert g_body["user"]["id"] == orig_user["id"]
    assert g_body["user"]["memberId"] == orig_user["memberId"]

    # Existing workspaces remain intact under Google session
    ws_list = client.get(
        "/api/v1/workspaces",
        headers={"Authorization": f"Bearer {g_body['accessToken']}"},
    )
    assert ws_list.status_code == 200
    assert any(item["name"] == "Karan Workspace" for item in ws_list.json())

    # Existing password login still works
    pwd_res = client.post(
        "/api/v1/auth/login",
        json={"email": "karan@orbitflow.com", "password": "KaranPassword123!"},
    )
    assert pwd_res.status_code == 200

    # Another Google sub claiming the same email is rejected with 409 Conflict
    conflict_res = client.post(
        "/api/v1/auth/google", json={"idToken": "tok-different-sub-same-email"}
    )
    assert conflict_res.status_code == 409

    # Inactive account cannot sign in with Google
    with db_session_factory() as db:
        u = db.get(User, orig_user["id"])
        assert u is not None
        u.is_active = False
        db.commit()
    inactive_res = client.post("/api/v1/auth/google", json={"idToken": "tok-karan-google"})
    assert inactive_res.status_code == 403


def test_google_login_validation_errors_and_rate_limit(client):
    # Blank token -> 422
    assert client.post("/api/v1/auth/google", json={"idToken": "   "}).status_code == 422

    def reject_all(raw_token: str) -> GoogleIdentity:
        raise UnauthorizedError("Invalid or expired Google credential.")

    client.app.state.google_token_verifier = reject_all
    client.app.state.auth_rate_limiter._hits.clear()

    for _ in range(10):
        resp = client.post("/api/v1/auth/google", json={"idToken": "invalid-tok"})
        assert resp.status_code == 401

    limited = client.post("/api/v1/auth/google", json={"idToken": "invalid-tok"})
    assert limited.status_code == 429
    assert "retry-after" in {k.lower() for k in limited.headers.keys()}
