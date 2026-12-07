from datetime import datetime, timedelta, timezone
import logging

from app.core.config import get_settings
from app.core.exceptions import (
    BadRequestError,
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
from app.models import (
    EmailVerificationToken,
    Member,
    PasswordResetToken,
    RefreshToken,
    User,
)
from app.repositories import (
    EmailVerificationTokenRepository,
    MemberRepository,
    PasswordResetTokenRepository,
    RefreshTokenRepository,
    UserRepository,
)
from app.schemas import (
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
    RegisterSessionResponse,
    ResendVerificationRequest,
    ResetPasswordRequest,
    UserResponse,
    VerifyEmailRequest,
)
from app.seed import get_initials, make_id
from app.services.activity_service import ActivityService
from app.services.email_service import EmailDeliveryError, EmailService

logger = logging.getLogger("orbitflow.auth")

RESEND_VERIFICATION_MESSAGE = (
    "If an unverified account exists for that email, a verification link has been sent."
)
FORGOT_PASSWORD_MESSAGE = (
    "If an account exists for that email, a password reset link has been sent."
)


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


class AuthService:
    """Business logic for registration, email verification, password reset, JWT auth, and refresh rotation."""

    def __init__(
        self,
        user_repo: UserRepository,
        refresh_token_repo: RefreshTokenRepository,
        member_repo: MemberRepository,
        activity_service: ActivityService,
        verification_token_repo: EmailVerificationTokenRepository | None = None,
        password_reset_token_repo: PasswordResetTokenRepository | None = None,
        email_service: EmailService | None = None,
    ) -> None:
        self.user_repo = user_repo
        self.refresh_token_repo = refresh_token_repo
        self.member_repo = member_repo
        self.activity_service = activity_service
        self.verification_token_repo = verification_token_repo
        self.password_reset_token_repo = password_reset_token_repo
        self.email_service = email_service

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

    def _create_and_send_verification(self, user: User) -> None:
        if self.verification_token_repo is None or self.email_service is None:
            raise ServiceUnavailableError("Email verification is not configured.")
        settings = get_settings()
        now = datetime.now(timezone.utc)
        self.verification_token_repo.invalidate_unused_for_user(user.id, now)
        raw_token = generate_refresh_token()
        record = EmailVerificationToken(
            id=make_id("evt"),
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(hours=settings.email_verification_expire_hours),
        )
        self.verification_token_repo.add(record)
        self.user_repo.db.flush()

        base_url = settings.frontend_base_url.rstrip("/")
        verify_url = f"{base_url}/verify-email?token={raw_token}"
        self.email_service.send_verification_email(
            to_email=user.email,
            full_name=user.full_name,
            verify_url=verify_url,
            expires_hours=settings.email_verification_expire_hours,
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
                    "This email is already associated with another verified account."
                )
        user.member_id = member.id

    def register(
        self,
        payload: RegisterRequest,
    ) -> tuple[RegisterResponse | RegisterSessionResponse, str | None]:
        clean_email = str(payload.email).strip().lower()
        if self.user_repo.get_by_email(clean_email) is not None:
            raise ConflictError("An account with this email already exists.")

        settings = get_settings()
        if not settings.require_email_verification:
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

        user = User(
            id=make_id("usr"),
            email=clean_email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            is_active=True,
            is_verified=False,
            verified_at=None,
            member_id=None,
        )
        self.user_repo.add(user)
        try:
            self._create_and_send_verification(user)
        except EmailDeliveryError as exc:
            self.user_repo.db.rollback()
            raise ServiceUnavailableError(
                "Unable to send verification email right now. Please try again shortly."
            ) from exc

        self.user_repo.commit()
        self.user_repo.refresh(user)
        return (
            RegisterResponse(
                detail="Registration successful. Please verify your email address before signing in.",
                email=user.email,
                verification_required=True,
                user=UserResponse.model_validate(user),
            ),
            None,
        )

    def verify_email(self, payload: VerifyEmailRequest) -> MessageResponse:
        if self.verification_token_repo is None:
            raise ServiceUnavailableError("Email verification is not configured.")
        now = datetime.now(timezone.utc)
        token_hash = hash_token(payload.token)
        record = self.verification_token_repo.get_by_token_hash(
            token_hash, for_update=True
        )
        if record is None or record.used_at is not None:
            raise BadRequestError("Verification link is invalid or has already been used.")
        if _ensure_utc(record.expires_at) <= now:
            raise BadRequestError("Verification link has expired. Please request a new one.")

        user = self.user_repo.get_by_id(record.user_id)
        if user is None:
            raise BadRequestError("Verification link is invalid.")
        if not user.is_active:
            raise ForbiddenError("Account is inactive.")

        record.used_at = now
        self.verification_token_repo.invalidate_unused_for_user(user.id, now)

        if not user.is_verified:
            user.is_verified = True
            user.verified_at = now

        self._link_or_create_member_for_user(user, "registered and verified email")

        self.user_repo.commit()
        return MessageResponse(detail="Email verified successfully. You can now sign in.")

    def resend_verification(self, payload: ResendVerificationRequest) -> MessageResponse:
        clean_email = str(payload.email).strip().lower()
        user = self.user_repo.get_by_email(clean_email)
        if user is None or not user.is_active or user.is_verified:
            return MessageResponse(detail=RESEND_VERIFICATION_MESSAGE)

        try:
            self._create_and_send_verification(user)
        except EmailDeliveryError:
            # Roll back and keep generic response so email delivery errors never reveal account existence.
            self.user_repo.db.rollback()
            logger.warning("Verification email delivery failed during resend request.")
            return MessageResponse(detail=RESEND_VERIFICATION_MESSAGE)

        self.user_repo.commit()
        return MessageResponse(detail=RESEND_VERIFICATION_MESSAGE)

    def forgot_password(self, payload: ForgotPasswordRequest) -> MessageResponse:
        if self.password_reset_token_repo is None or self.email_service is None:
            return MessageResponse(detail=FORGOT_PASSWORD_MESSAGE)

        clean_email = str(payload.email).strip().lower()
        user = self.user_repo.get_by_email(clean_email)
        if user is None or not user.is_active:
            return MessageResponse(detail=FORGOT_PASSWORD_MESSAGE)

        settings = get_settings()
        now = datetime.now(timezone.utc)
        self.password_reset_token_repo.invalidate_unused_for_user(user.id, now)
        raw_token = generate_refresh_token()
        reset_record = PasswordResetToken(
            id=make_id("prt"),
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(minutes=settings.password_reset_expire_minutes),
        )
        self.password_reset_token_repo.add(reset_record)
        self.user_repo.db.flush()

        base_url = settings.frontend_base_url.rstrip("/")
        reset_url = f"{base_url}/reset-password?token={raw_token}"
        try:
            self.email_service.send_password_reset_email(
                to_email=user.email,
                full_name=user.full_name,
                reset_url=reset_url,
                expires_minutes=settings.password_reset_expire_minutes,
            )
        except EmailDeliveryError:
            # Roll back without revealing account existence or error specifics to caller.
            self.user_repo.db.rollback()
            logger.warning("Password reset email delivery failed for a user request.")
            return MessageResponse(detail=FORGOT_PASSWORD_MESSAGE)

        self.user_repo.commit()
        return MessageResponse(detail=FORGOT_PASSWORD_MESSAGE)

    def reset_password(self, payload: ResetPasswordRequest) -> MessageResponse:
        if self.password_reset_token_repo is None:
            raise ServiceUnavailableError("Password reset is not configured.")

        now = datetime.now(timezone.utc)
        token_hash = hash_token(payload.token)
        record = self.password_reset_token_repo.get_by_token_hash(
            token_hash, for_update=True
        )
        if record is None or record.used_at is not None:
            raise BadRequestError("Password reset link is invalid or has already been used.")
        if _ensure_utc(record.expires_at) <= now:
            raise BadRequestError("Password reset link has expired. Please request a new one.")

        user = self.user_repo.get_by_id(record.user_id)
        if user is None:
            raise BadRequestError("Password reset link is invalid.")
        if not user.is_active:
            raise ForbiddenError("Account is inactive.")

        user.password_hash = hash_password(payload.new_password)
        record.used_at = now
        self.password_reset_token_repo.invalidate_unused_for_user(user.id, now)
        self.refresh_token_repo.revoke_all_for_user(user.id, now)
        self.user_repo.commit()
        return MessageResponse(
            detail="Password has been reset successfully. You can now sign in with your new password."
        )

    def login(self, payload: LoginRequest) -> tuple[AuthResponse, str]:
        clean_email = str(payload.email).strip().lower()
        user = self.user_repo.get_by_email(clean_email)
        if user is None:
            dummy_verify_password(payload.password)
            raise UnauthorizedError("Invalid email or password.")
        if not verify_password(payload.password, user.password_hash):
            raise UnauthorizedError("Invalid email or password.")
        if not user.is_active:
            raise ForbiddenError("Account is inactive.")
        if not user.is_verified:
            raise ForbiddenError(
                "Please verify your email address before signing in."
            )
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
        if not user.is_verified:
            raise ForbiddenError("Email address is not verified.")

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
        if not user.is_verified:
            raise ForbiddenError("Email address is not verified.")
        return user
