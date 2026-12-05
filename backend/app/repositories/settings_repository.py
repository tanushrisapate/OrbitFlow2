from sqlalchemy import select

from app.models import UserSettings
from app.repositories.base import BaseRepository
from app.seed import reset_member_demo_data


class SettingsRepository(BaseRepository):
    """Data-access operations for per-member UserSettings records."""

    def get_by_member_id(self, member_id: str) -> UserSettings | None:
        stmt = select(UserSettings).where(UserSettings.member_id == member_id)
        return self.db.scalar(stmt)

    def reset_demo_for_member(self, member_id: str) -> None:
        reset_member_demo_data(self.db, member_id)
