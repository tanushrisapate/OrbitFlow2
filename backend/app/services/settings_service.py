from app.models import UserSettings
from app.repositories import MemberRepository, SettingsRepository
from app.schemas import SettingsUpdate
from app.seed import DEFAULT_OWNER_ID, get_initials


class SettingsService:
    """Business logic for user preferences and demo state reset."""

    def __init__(
        self,
        settings_repo: SettingsRepository,
        member_repo: MemberRepository,
    ) -> None:
        self.settings_repo = settings_repo
        self.member_repo = member_repo

    def get_or_create_settings(self) -> UserSettings:
        record = self.settings_repo.get_singleton()
        if record is None:
            record = UserSettings(
                id=1,
                user_name="Tanushri Sapate",
                user_email="tanushri@orbitflow.com",
                user_role="Workspace Owner",
                default_view="kanban",
                show_toasts=True,
                compact_cards=False,
            )
            self.settings_repo.add(record)
            self.settings_repo.commit()
            self.settings_repo.refresh(record)
        return record

    def update_settings(self, payload: SettingsUpdate) -> UserSettings:
        record = self.get_or_create_settings()
        if payload.user_name is not None:
            record.user_name = payload.user_name
        if payload.user_email is not None:
            record.user_email = str(payload.user_email).strip().lower()
        if payload.user_role is not None:
            record.user_role = payload.user_role.strip() or "Workspace Owner"
        if payload.default_view is not None:
            record.default_view = payload.default_view
        if payload.show_toasts is not None:
            record.show_toasts = payload.show_toasts
        if payload.compact_cards is not None:
            record.compact_cards = payload.compact_cards

        if payload.user_name is not None or payload.user_email is not None:
            owner = self.member_repo.get_by_id(DEFAULT_OWNER_ID)
            if owner is not None:
                owner.name = record.user_name
                owner.initials = get_initials(record.user_name)
                owner.email = record.user_email

        self.settings_repo.commit()
        self.settings_repo.refresh(record)
        return record

    def reset_demo(self) -> UserSettings:
        """Reset the database to default demo data and return restored settings."""
        self.settings_repo.reset_demo()
        return self.get_or_create_settings()
