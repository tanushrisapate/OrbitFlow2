from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
import jwt

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError

_password_hasher = PasswordHasher()
_DUMMY_PASSWORD_HASH = _password_hasher.hash("orbitflow-timing-mitigation-dummy-secret")


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def dummy_verify_password(password: str) -> None:
    """Execute a constant-shape Argon2id check for unknown-user login timing parity."""
    verify_password(password, _DUMMY_PASSWORD_HASH)


def create_access_token(
    *,
    subject: str,
    email: str,
    member_id: str | None = None,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Create a signed HS256 JWT access token and return (token, expires_in_seconds)."""
    settings = get_settings()
    ttl = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    now = datetime.now(timezone.utc)
    expire_at = now + ttl
    payload: dict[str, Any] = {
        "sub": subject,
        "email": email,
        "memberId": member_id,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expire_at.timestamp()),
        "jti": secrets.token_hex(12),
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, int(ttl.total_seconds())


def decode_access_token(token: str) -> dict[str, Any]:
    """Validate and decode a JWT access token, raising UnauthorizedError on failure."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Access token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid access token.") from exc

    if payload.get("type") != "access":
        raise UnauthorizedError("Invalid token type.")
    return payload


def generate_refresh_token() -> str:
    """Generate a cryptographically random opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_token(raw_token: str) -> str:
    """Hash a refresh token with SHA-256 for safe database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
