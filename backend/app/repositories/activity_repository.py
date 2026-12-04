from sqlalchemy import and_, or_, select

from app.models import Activity
from app.repositories.base import BaseRepository


class ActivityRepository(BaseRepository):
    """Data-access operations for Activity timeline records."""

    def list_all(
        self,
        *,
        project_id: str | None = None,
        project_ids: set[str] | None = None,
        actor_ids: set[str] | None = None,
        activity_type: str | None = None,
        q: str | None = None,
    ) -> list[Activity]:
        stmt = select(Activity).order_by(Activity.created_at.desc())
        if project_ids is not None:
            if not project_ids and not actor_ids:
                return []
            clauses = []
            if project_ids:
                clauses.append(Activity.project_id.in_(project_ids))
            if actor_ids:
                clauses.append(and_(Activity.project_id.is_(None), Activity.actor_id.in_(actor_ids)))
            stmt = stmt.where(or_(*clauses))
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
