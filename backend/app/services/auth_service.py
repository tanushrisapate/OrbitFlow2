from datetime import datetime, timedelta, timezone

from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models import Member, RefreshToken, User
from app.repositories import MemberRepository, RefreshTokenRepository, UserRepository
from app.schemas import AuthResponse, LoginRequest, LogoutRequest, RefreshRequest, RegisterRequest, UserResponse
from app.seed import get_initials, make_id
from app.services.activity_service import ActivityService


class AuthService:
    """Business logic for user registration, login, JWT access tokens, refresh rotation, and logout."""

    def __init__(
        self,
        user_repo: UserRepository,
        refresh_token_repo: RefreshTokenRepository,
        member_repo: MemberRepository,
        activity_service: ActivityService,
    ) -> None:
        self.user_repo = user_repo
        self.refresh_token_repo = refresh_token_repo
        self.member_repo = member_repo
        self.activity_service = activity_service

    def _issue_tokens(self, user: User) -> AuthResponse:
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

        return AuthResponse(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in=expires_in,
            user=UserResponse.model_validate(user),
        )

    def register(self, payload: RegisterRequest) -> AuthResponse:
        clean_email = str(payload.email).strip().lower()
        if self.user_repo.get_by_email(clean_email) is not None:
            raise ConflictError("An account with this email already exists.")

        member = self.member_repo.get_by_email(clean_email)
        if member is not None and not get_settings().is_development:
            raise ConflictError("An account with this email already exists.")
        if member is None:
            member = Member(
                id=make_id("m"),
                name=payload.full_name,
                initials=get_initials(payload.full_name),
                email=clean_email,
                role="Member",
                palette_index=self.member_repo.count() % 6,
            )
            self.member_repo.add(member)
            self.activity_service.record_activity(
                activity_type="member",
                actor_id=member.id,
                message=f"registered and joined as {member.role}",
                detail=member.email,
            )

        user = User(
            id=make_id("usr"),
            email=clean_email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            is_active=True,
            member_id=member.id,
        )
        self.user_repo.add(user)
        self.user_repo.commit()
        self.user_repo.refresh(user)
        return self._issue_tokens(user)

    def login(self, payload: LoginRequest) -> AuthResponse:
        clean_email = str(payload.email).strip().lower()
        user = self.user_repo.get_by_email(clean_email)
        if user is None or not verify_password(payload.password, user.password_hash):
            raise UnauthorizedError("Invalid email or password.")
        if not user.is_active:
            raise ForbiddenError("Account is inactive.")
        return self._issue_tokens(user)

    def refresh(self, payload: RefreshRequest) -> AuthResponse:
        now = datetime.now(timezone.utc)
        token_hash = hash_token(payload.refresh_token)
        stored = self.refresh_token_repo.get_by_token_hash(token_hash, for_update=True)
        if stored is None:
            raise UnauthorizedError("Invalid refresh token.")

        if stored.revoked_at is not None:
            # Defend against refresh token replay by revoking all active tokens for this user.
            self.refresh_token_repo.revoke_all_for_user(stored.user_id, now)
            self.refresh_token_repo.commit()
            raise UnauthorizedError("Refresh token has been revoked.")

        expires_at = stored.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= now:
            raise UnauthorizedError("Refresh token has expired.")

        user = self.user_repo.get_by_id(stored.user_id)
        if user is None:
            raise UnauthorizedError("User not found.")
        if not user.is_active:
            raise ForbiddenError("Account is inactive.")

        stored.revoked_at = now
        return self._issue_tokens(user)

    def logout(self, payload: LogoutRequest) -> None:
        token_hash = hash_token(payload.refresh_token)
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
