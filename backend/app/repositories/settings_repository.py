from app.models import UserSettings
from app.repositories.base import BaseRepository
from app.seed import reset_demo_data


class SettingsRepository(BaseRepository):
    """Data-access operations for UserSettings singleton record."""

    def get_singleton(self) -> UserSettings | None:
        return self.db.get(UserSettings, 1)

    def reset_demo(self) -> None:
        reset_demo_data(self.db)
