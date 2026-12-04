from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from app.models import Project
from app.repositories.base import BaseRepository


class ProjectRepository(BaseRepository):
    """Data-access operations for Project records."""

    def list_all(
        self,
        *,
        workspace_id: str | None = None,
        q: str | None = None,
    ) -> list[Project]:
        stmt = select(Project).options(
            selectinload(Project.members),
            selectinload(Project.tasks),
        )
        if workspace_id:
            stmt = stmt.where(Project.workspace_id == workspace_id)
        if q and q.strip():
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(Project.name.ilike(pattern), Project.description.ilike(pattern))
            )
        return list(self.db.scalars(stmt))

    def get_by_id(self, project_id: str, *, with_members: bool = False) -> Project | None:
        if not with_members:
            return self.db.get(Project, project_id)
        stmt = (
            select(Project)
            .options(selectinload(Project.members))
            .where(Project.id == project_id)
        )
        return self.db.scalar(stmt)

    def list_ids_by_workspace(self, workspace_id: str) -> set[str]:
        return set(self.db.scalars(select(Project.id).where(Project.workspace_id == workspace_id)))
