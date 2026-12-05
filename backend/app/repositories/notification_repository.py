from sqlalchemy import func, or_, select, update

from app.models import Notification
from app.repositories.base import BaseRepository


class NotificationRepository(BaseRepository):
    """Data-access operations for Notification records."""

    def list_all(self, *, limit: int | None = None, offset: int = 0) -> list[Notification]:
        stmt = select(Notification).order_by(Notification.created_at.desc())
        if offset > 0:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self.db.scalars(stmt))

    def list_by_recipient(
        self,
        recipient_id: str,
        *,
        project_ids: set[str] | None = None,
        unread_only: bool | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Notification]:
        items, _ = self.list_by_recipient_with_total(
            recipient_id,
            project_ids=project_ids,
            unread_only=unread_only,
            limit=limit,
            offset=offset,
        )
        return items

    def list_by_recipient_with_total(
        self,
        recipient_id: str,
        *,
        project_ids: set[str] | None = None,
        unread_only: bool | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[list[Notification], int]:
        stmt = select(Notification).where(Notification.recipient_id == recipient_id)
        if project_ids is not None:
            global_clause = or_(
                Notification.project_id.is_(None),
                Notification.project_id == "",
                Notification.project_id == "all",
            )
            if project_ids:
                stmt = stmt.where(or_(global_clause, Notification.project_id.in_(project_ids)))
            else:
                stmt = stmt.where(global_clause)
        if unread_only is True:
            stmt = stmt.where(Notification.read.is_(False))
        elif unread_only is False:
            stmt = stmt.where(Notification.read.is_(True))

        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        ordered = stmt.order_by(Notification.created_at.desc())
        if offset > 0:
            ordered = ordered.offset(offset)
        if limit is not None:
            ordered = ordered.limit(limit)
        return list(self.db.scalars(ordered)), total

    def get_by_id(self, notification_id: str) -> Notification | None:
        return self.db.get(Notification, notification_id)

    def mark_all_read(self) -> None:
        self.db.execute(update(Notification).values(read=True))

    def mark_all_read_for_recipient(self, recipient_id: str) -> None:
        self.db.execute(
            update(Notification)
            .where(Notification.recipient_id == recipient_id)
            .values(read=True)
        )

    def delete_by_project_ids(self, project_ids: set[str]) -> None:
        if not project_ids:
            return
        stale = self.db.scalars(
            select(Notification).where(Notification.project_id.in_(project_ids))
        )
        for item in stale:
            self.db.delete(item)
