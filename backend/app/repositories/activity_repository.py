from sqlalchemy import and_, func, or_, select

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
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Activity]:
        items, _ = self.list_all_with_total(
            project_id=project_id,
            project_ids=project_ids,
            actor_ids=actor_ids,
            activity_type=activity_type,
            q=q,
            limit=limit,
            offset=offset,
        )
        return items

    def list_all_with_total(
        self,
        *,
        project_id: str | None = None,
        project_ids: set[str] | None = None,
        actor_ids: set[str] | None = None,
        activity_type: str | None = None,
        q: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[list[Activity], int]:
        stmt = select(Activity)
        if project_ids is not None:
            if not project_ids and not actor_ids:
                return [], 0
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
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        ordered = stmt.order_by(Activity.created_at.desc())
        if offset > 0:
            ordered = ordered.offset(offset)
        if limit is not None:
            ordered = ordered.limit(limit)
        return list(self.db.scalars(ordered)), total
