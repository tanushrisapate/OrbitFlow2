from sqlalchemy import and_, delete, func, or_, select

from app.models import Activity
from app.repositories.base import BaseRepository


class ActivityRepository(BaseRepository):
    """Data-access operations for Activity timeline records."""

    def list_all(
        self,
        *,
        project_id: str | None = None,
        workspace_id: str | None = None,
        workspace_ids: set[str] | None = None,
        project_ids: set[str] | None = None,
        private_actor_id: str | None = None,
        activity_type: str | None = None,
        q: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Activity]:
        items, _ = self.list_all_with_total(
            project_id=project_id,
            workspace_id=workspace_id,
            workspace_ids=workspace_ids,
            project_ids=project_ids,
            private_actor_id=private_actor_id,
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
        workspace_id: str | None = None,
        workspace_ids: set[str] | None = None,
        project_ids: set[str] | None = None,
        private_actor_id: str | None = None,
        activity_type: str | None = None,
        q: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[list[Activity], int]:
        if (
            project_id is None
            and workspace_ids is None
            and project_ids is None
            and private_actor_id is None
        ):
            raise ValueError("Activity query requires an authorization scope.")

        stmt = select(Activity)
        if project_id is not None:
            stmt = stmt.where(Activity.project_id == project_id)
            if workspace_id is not None:
                stmt = stmt.where(Activity.workspace_id == workspace_id)
        else:
            clauses = []
            if project_ids:
                clauses.append(Activity.project_id.in_(project_ids))
            if workspace_ids:
                clauses.append(
                    and_(
                        Activity.project_id.is_(None),
                        Activity.workspace_id.in_(workspace_ids),
                    )
                )
            if private_actor_id:
                clauses.append(
                    and_(
                        Activity.project_id.is_(None),
                        Activity.workspace_id.is_(None),
                        Activity.actor_id == private_actor_id,
                    )
                )
            if not clauses:
                return [], 0
            stmt = stmt.where(or_(*clauses))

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

    def delete_by_project_ids(self, project_ids: set[str]) -> None:
        if not project_ids:
            return
        self.db.execute(delete(Activity).where(Activity.project_id.in_(project_ids)))

    def delete_by_workspace_id(self, workspace_id: str) -> None:
        self.db.execute(delete(Activity).where(Activity.workspace_id == workspace_id))
