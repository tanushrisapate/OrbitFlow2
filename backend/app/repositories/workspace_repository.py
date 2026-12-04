from sqlalchemy import asc, desc, or_, select
from sqlalchemy.orm import selectinload

from app.models import Workspace
from app.repositories.base import BaseRepository


class WorkspaceRepository(BaseRepository):
    """Data-access operations for Workspace records."""

    def list_all(
        self,
        *,
        q: str | None = None,
        sort_by: str = "recent",
        sort_order: str = "desc",
    ) -> list[Workspace]:
        stmt = select(Workspace).options(selectinload(Workspace.members))
        if q and q.strip():
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(Workspace.name.ilike(pattern), Workspace.description.ilike(pattern))
            )

        column = Workspace.name if sort_by == "name" else Workspace.created_at
        order_fn = asc if sort_order == "asc" else desc
        stmt = stmt.order_by(order_fn(column))
        return list(self.db.scalars(stmt))

    def get_by_id(self, workspace_id: str, *, with_members: bool = False) -> Workspace | None:
        if not with_members:
            return self.db.get(Workspace, workspace_id)
        stmt = (
            select(Workspace)
            .options(selectinload(Workspace.members))
            .where(Workspace.id == workspace_id)
        )
        return self.db.scalar(stmt)

    def list_by_ids(self, workspace_ids: list[str], *, with_members: bool = False) -> list[Workspace]:
        if not workspace_ids:
            return []
        stmt = select(Workspace).where(Workspace.id.in_(workspace_ids))
        if with_members:
            stmt = stmt.options(selectinload(Workspace.members))
        return list(self.db.scalars(stmt))
