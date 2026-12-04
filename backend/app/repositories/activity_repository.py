from sqlalchemy import or_, select

from app.models import Activity
from app.repositories.base import BaseRepository


class ActivityRepository(BaseRepository):
    """Data-access operations for Activity timeline records."""

    def list_all(
        self,
        *,
        project_id: str | None = None,
        activity_type: str | None = None,
        q: str | None = None,
    ) -> list[Activity]:
        stmt = select(Activity).order_by(Activity.created_at.desc())
        if project_id:
            stmt = stmt.where(Activity.project_id == project_id)
        if activity_type:
            stmt = stmt.where(Activity.type == activity_type)
        if q and q.strip():
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Activity.message.ilike(pattern),
                    Activity.detail.ilike(pattern),
                    Activity.comment_text.ilike(pattern),
                )
            )
        return list(self.db.scalars(stmt))
