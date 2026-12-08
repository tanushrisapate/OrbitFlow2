from __future__ import annotations

from dataclasses import dataclass

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2 import id_token as google_id_token

from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError, UnauthorizedError

GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})


@dataclass(frozen=True, slots=True)
class GoogleIdentity:
    sub: str
    email: str
    full_name: str
    email_verified: bool


def verify_google_id_token(raw_token: str) -> GoogleIdentity:
    settings = get_settings()
    client_id = settings.google_client_id.strip()
    if not client_id:
        raise ServiceUnavailableError("Google sign-in is not configured.")

    token = raw_token.strip()
    if not token:
        raise UnauthorizedError("Google ID token is required.")

    try:
        claims = google_id_token.verify_oauth2_token(
            token,
            GoogleAuthRequest(),
            audience=client_id,
        )
    except (GoogleAuthError, ValueError) as exc:
        raise UnauthorizedError("Invalid or expired Google credential.") from exc

    if not isinstance(claims, dict):
        raise UnauthorizedError("Invalid Google credential payload.")

    issuer = str(claims.get("iss") or "").strip()
    if issuer not in GOOGLE_ISSUERS:
        raise UnauthorizedError("Invalid Google credential issuer.")

    audience = claims.get("aud")
    if audience != client_id:
        raise UnauthorizedError("Invalid Google credential audience.")

    if claims.get("email_verified") is not True:
        raise UnauthorizedError(
            "Google account email address must be verified before signing in."
        )

    sub = str(claims.get("sub") or "").strip()
    if not sub:
        raise UnauthorizedError("Google credential is missing subject identifier.")

    email = str(claims.get("email") or "").strip().lower()
    if not email:
        raise UnauthorizedError("Google credential did not return an email address.")

    raw_name = str(claims.get("name") or "").strip()
    fallback_name = email.split("@", 1)[0].strip() or "Orbit Flow User"
    full_name = (raw_name or fallback_name)[:120]

    return GoogleIdentity(
        sub=sub,
        email=email,
        full_name=full_name,
        email_verified=True,
    )
