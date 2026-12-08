from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import logging

from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    ServiceUnavailableError,
    UnauthorizedError,
)
from app.core.security import (
    create_access_token,
    decode_access_token,
    dummy_verify_password,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models import Member, RefreshToken, User
from app.repositories import MemberRepository, RefreshTokenRepository, UserRepository
from app.schemas import (
    AuthResponse,
    ForgotPasswordRequest,
    GoogleLoginRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    RegisterSessionResponse,
    ResetPasswordRequest,
    UserResponse,
)
from app.seed import get_initials, make_id
from app.services.activity_service import ActivityService
from app.services.google_auth import GoogleIdentity, verify_google_id_token

logger = logging.getLogger("orbitflow.auth")

PASSWORD_RESET_DISABLED_MESSAGE = (
    "Password reset via email is unavailable because outbound email delivery is disabled. "
    "Sign in with Google or use your existing password."
)


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


class AuthService:
    """Business logic for registration, password login, Google OAuth, JWT auth, and refresh rotation."""

    def __init__(
        self,
        user_repo: UserRepository,
        refresh_token_repo: RefreshTokenRepository,
        member_repo: MemberRepository,
        activity_service: ActivityService,
        google_token_verifier: Callable[[str], GoogleIdentity] | None = None,
    ) -> None:
        self.user_repo = user_repo
        self.refresh_token_repo = refresh_token_repo
        self.member_repo = member_repo
        self.activity_service = activity_service
        self.google_token_verifier = google_token_verifier or verify_google_id_token

    def _issue_tokens(self, user: User) -> tuple[AuthResponse, str]:
        settings = get_settings()
        access_token, expires_in = create_access_token(
            subject=user.id,
            email=user.email,
            member_id=user.member_id,
        )
        raw_refresh = generate_refresh_token()
        refresh_record = RefreshToken(
            id=make_id("rt"),
            user_id=user.id,
            token_hash=hash_token(raw_refresh),
            expires_at=datetime.now(timezone.utc)
            + timedelta(days=settings.refresh_token_expire_days),
        )
        self.refresh_token_repo.add(refresh_record)
        self.refresh_token_repo.commit()

        return (
            AuthResponse(
                access_token=access_token,
                expires_in=expires_in,
                user=UserResponse.model_validate(user),
            ),
            raw_refresh,
        )

    def _link_or_create_member_for_user(
        self,
        user: User,
        activity_message: str,
    ) -> None:
        if user.member_id is not None:
            return
        member = self.member_repo.get_by_email(user.email)
        if member is None:
            member = Member(
                id=make_id("m"),
                name=user.full_name,
                initials=get_initials(user.full_name),
                email=user.email,
                role="Member",
                palette_index=self.member_repo.count() % 6,
            )
            self.member_repo.add(member)
            self.user_repo.db.flush()
            self.activity_service.record_activity(
                activity_type="member",
                actor_id=member.id,
                workspace_id=None,
                project_id=None,
                message=f"{activity_message} as {member.role}",
                detail=None,
            )
        else:
            existing_owner = self.user_repo.get_by_member_id(member.id)
            if existing_owner is not None and existing_owner.id != user.id:
                raise ConflictError(
                    "This email is already associated with another account."
                )
        user.member_id = member.id

    def _mark_verified_and_link_member(self, user: User, activity_message: str) -> None:
        if not user.is_verified:
            user.is_verified = True
            user.verified_at = datetime.now(timezone.utc)
        if user.member_id is None:
            self._link_or_create_member_for_user(user, activity_message)

    def register(
        self,
        payload: RegisterRequest,
    ) -> tuple[RegisterSessionResponse, str]:
        clean_email = str(payload.email).strip().lower()
        if self.user_repo.get_by_email(clean_email) is not None:
            raise ConflictError("An account with this email already exists.")

        now = datetime.now(timezone.utc)
        user = User(
            id=make_id("usr"),
            email=clean_email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            is_active=True,
            is_verified=True,
            verified_at=now,
            member_id=None,
        )
        self.user_repo.add(user)
        self.user_repo.db.flush()
        self._link_or_create_member_for_user(user, "registered")
        self.user_repo.db.flush()
        auth_response, raw_refresh = self._issue_tokens(user)
        return (
            RegisterSessionResponse(
                detail="Registration successful. You are now signed in.",
                email=user.email,
                verification_required=False,
                access_token=auth_response.access_token,
                token_type=auth_response.token_type,
                expires_in=auth_response.expires_in,
                user=auth_response.user,
            ),
            raw_refresh,
        )

    def forgot_password(self, payload: ForgotPasswordRequest) -> MessageResponse:
        raise ServiceUnavailableError(PASSWORD_RESET_DISABLED_MESSAGE)

    def reset_password(self, payload: ResetPasswordRequest) -> MessageResponse:
        raise ServiceUnavailableError(PASSWORD_RESET_DISABLED_MESSAGE)

    def login(self, payload: LoginRequest) -> tuple[AuthResponse, str]:
        clean_email = str(payload.email).strip().lower()
        user = self.user_repo.get_by_email(clean_email)
        if user is None or user.password_hash is None:
            dummy_verify_password(payload.password)
            raise UnauthorizedError("Invalid email or password.")
        if not verify_password(payload.password, user.password_hash):
            raise UnauthorizedError("Invalid email or password.")
        if not user.is_active:
            raise ForbiddenError("Account is inactive.")
        self._mark_verified_and_link_member(user, "activated workspace membership")
        self.user_repo.db.flush()
        return self._issue_tokens(user)

    def google_login(self, payload: GoogleLoginRequest) -> tuple[AuthResponse, str]:
        identity = self.google_token_verifier(payload.id_token)
        if not identity.email_verified:
            raise UnauthorizedError(
                "Google account email address must be verified before signing in."
            )

        user = self.user_repo.get_by_google_sub(identity.sub)
        if user is not None:
            if not user.is_active:
                raise ForbiddenError("Account is inactive.")
            self._mark_verified_and_link_member(user, "signed in with Google")
            self.user_repo.db.flush()
            return self._issue_tokens(user)

        clean_email = identity.email.strip().lower()
        existing_user = self.user_repo.get_by_email(clean_email)
        if existing_user is not None:
            if not existing_user.is_active:
                raise ForbiddenError("Account is inactive.")
            if (
                existing_user.google_sub is not None
                and existing_user.google_sub != identity.sub
            ):
                raise ConflictError(
                    "This email address is already linked to a different Google account."
                )
            existing_user.google_sub = identity.sub
            self._mark_verified_and_link_member(existing_user, "linked Google account")
            self.user_repo.db.flush()
            return self._issue_tokens(existing_user)

        now = datetime.now(timezone.utc)
        user = User(
            id=make_id("usr"),
            email=clean_email,
            full_name=identity.full_name,
            password_hash=None,
            google_sub=identity.sub,
            is_active=True,
            is_verified=True,
            verified_at=now,
            member_id=None,
        )
        self.user_repo.add(user)
        self.user_repo.db.flush()
        self._link_or_create_member_for_user(user, "joined with Google")
        self.user_repo.db.flush()
        return self._issue_tokens(user)

    def refresh(self, refresh_token: str) -> tuple[AuthResponse, str]:
        now = datetime.now(timezone.utc)
        token_hash = hash_token(refresh_token)
        stored = self.refresh_token_repo.get_by_token_hash(token_hash, for_update=True)
        if stored is None:
            raise UnauthorizedError("Invalid refresh token.")

        if stored.revoked_at is not None:
            # Defend against refresh token replay by revoking all active tokens for this user.
            self.refresh_token_repo.revoke_all_for_user(stored.user_id, now)
            self.refresh_token_repo.commit()
            raise UnauthorizedError("Refresh token has been revoked.")

        if _ensure_utc(stored.expires_at) <= now:
            raise UnauthorizedError("Refresh token has expired.")

        user = self.user_repo.get_by_id(stored.user_id)
        if user is None:
            raise UnauthorizedError("User not found.")
        if not user.is_active:
            raise ForbiddenError("Account is inactive.")

        stored.revoked_at = now
        return self._issue_tokens(user)

    def logout(self, refresh_token: str) -> None:
        token_hash = hash_token(refresh_token)
        stored = self.refresh_token_repo.get_by_token_hash(token_hash, for_update=True)
        if stored is None:
            raise UnauthorizedError("Invalid refresh token.")
        if stored.revoked_at is None:
            stored.revoked_at = datetime.now(timezone.utc)
            self.refresh_token_repo.commit()

    def get_user_from_access_token(self, token: str) -> User:
        payload = decode_access_token(token)
        user = self.user_repo.get_by_id(str(payload["sub"]))
        if user is None:
            raise UnauthorizedError("User not found.")
        if not user.is_active:
            raise ForbiddenError("Account is inactive.")
        return user
