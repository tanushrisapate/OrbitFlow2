from app.core.config import get_settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.models import Member, UserSettings
from app.repositories import MemberRepository, SettingsRepository, UserRepository
from app.schemas import SettingsUpdate
from app.seed import DEFAULT_OWNER_ID, get_initials
from app.services.authorization_service import AuthorizationService, require_actor_authz


class SettingsService:
    """Business logic for per-user preferences, profile sync, and demo state reset."""

    def __init__(
        self,
        settings_repo: SettingsRepository,
        member_repo: MemberRepository,
        user_repo: UserRepository | None = None,
        authz: AuthorizationService | None = None,
    ) -> None:
        self.settings_repo = settings_repo
        self.member_repo = member_repo
        self.user_repo = user_repo
        self.authz = authz

    @staticmethod
    def _default_role_for_member(member: Member) -> str:
        return "Workspace Owner" if member.id == DEFAULT_OWNER_ID else member.role

    def get_or_create_settings(
        self, *, actor_member_id: str | None = None
    ) -> UserSettings:
        """Return the authenticated member's settings, creating defaults on first access."""
        member_id, _ = require_actor_authz(
            actor_member_id, self.authz, action="access settings"
        )
        record = self.settings_repo.get_by_member_id(member_id)
        if record is not None:
            return record

        member = self.member_repo.get_by_id(member_id)
        if member is None:
            raise NotFoundError("Member not found.")

        record = UserSettings(
            member_id=member.id,
            user_name=member.name,
            user_email=member.email,
            user_role=self._default_role_for_member(member),
            default_view="kanban",
            show_toasts=True,
            compact_cards=False,
        )
        self.settings_repo.add(record)
        self.settings_repo.commit()
        self.settings_repo.refresh(record)
        return record

    def update_settings(
        self, payload: SettingsUpdate, *, actor_member_id: str | None = None
    ) -> UserSettings:
        """Update only the authenticated member's settings and linked profile."""
        member_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="update settings"
        )
        record = self.get_or_create_settings(actor_member_id=member_id)

        if payload.user_email is not None:
            clean_email = str(payload.user_email).strip().lower()
            existing_member = self.member_repo.get_by_email(
                clean_email, exclude_member_id=member_id
            )
            if existing_member is not None:
                visible_ids = authz.get_accessible_member_ids(member_id)
                if existing_member.id not in visible_ids:
                    raise BadRequestError("Unable to update email address.")
                raise BadRequestError("A team member with this email already exists.")
            if self.user_repo is not None:
                existing_user = self.user_repo.get_by_email(clean_email)
                if existing_user is not None and existing_user.member_id != member_id:
                    raise BadRequestError("Unable to update email address.")
            record.user_email = clean_email

        if payload.user_name is not None:
            record.user_name = payload.user_name
        if payload.user_role is not None:
            record.user_role = payload.user_role.strip() or record.user_role
        if payload.default_view is not None:
            record.default_view = payload.default_view
        if payload.show_toasts is not None:
            record.show_toasts = payload.show_toasts
        if payload.compact_cards is not None:
            record.compact_cards = payload.compact_cards

        if payload.user_name is not None or payload.user_email is not None:
            member = self.member_repo.get_by_id(member_id)
            if member is not None:
                member.name = record.user_name
                member.initials = get_initials(record.user_name)
                member.email = record.user_email
            if self.user_repo is not None:
                user = self.user_repo.get_by_member_id(member_id)
                if user is not None:
                    user.full_name = record.user_name
                    user.email = record.user_email

        self.settings_repo.commit()
        self.settings_repo.refresh(record)
        return record

    def reset_demo(self, *, actor_member_id: str | None = None) -> UserSettings:
        """Reset only the calling owner's demo data (development-only)."""
        if not get_settings().is_development:
            raise NotFoundError("Demo reset is only available in development.")
        target_member_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="reset demo data"
        )
        authz.require_demo_reset_access(target_member_id)
        self.settings_repo.reset_demo_for_member(target_member_id)
        return self.get_or_create_settings(actor_member_id=target_member_id)
