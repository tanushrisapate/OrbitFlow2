from sqlalchemy import select, update

from app.models import Notification
from app.repositories.base import BaseRepository


class NotificationRepository(BaseRepository):
    """Data-access operations for Notification records."""

    def list_all(self) -> list[Notification]:
        stmt = select(Notification).order_by(Notification.created_at.desc())
        return list(self.db.scalars(stmt))

    def get_by_id(self, notification_id: str) -> Notification | None:
        return self.db.get(Notification, notification_id)

    def mark_all_read(self) -> None:
        self.db.execute(update(Notification).values(read=True))

    def delete_by_project_ids(self, project_ids: set[str]) -> None:
        if not project_ids:
            return
        stale = self.db.scalars(
            select(Notification).where(Notification.project_id.in_(project_ids))
        )
        for item in stale:
            self.db.delete(item)
