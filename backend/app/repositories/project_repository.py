from sqlalchemy import delete, or_, select
from sqlalchemy.orm import selectinload

from app.models import Project, ProjectMember
from app.repositories.base import BaseRepository


class ProjectRepository(BaseRepository):
    """Data-access operations for Project and ProjectMember records."""

    def list_all(
        self,
        *,
        workspace_id: str | None = None,
        workspace_ids: set[str] | None = None,
        project_ids: set[str] | None = None,
        q: str | None = None,
    ) -> list[Project]:
        if workspace_ids is not None and not workspace_ids:
            return []
        if project_ids is not None and not project_ids:
            return []
        stmt = select(Project).options(
            selectinload(Project.memberships),
            selectinload(Project.members),
            selectinload(Project.tasks),
        )
        if workspace_ids is not None:
            stmt = stmt.where(Project.workspace_id.in_(workspace_ids))
        if project_ids is not None:
            stmt = stmt.where(Project.id.in_(project_ids))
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
            .options(
                selectinload(Project.memberships),
                selectinload(Project.members),
                selectinload(Project.workspace),
            )
            .where(Project.id == project_id)
        )
        return self.db.scalar(stmt)

    def get_membership(self, project_id: str, member_id: str) -> ProjectMember | None:
        stmt = select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.member_id == member_id,
        )
        return self.db.scalar(stmt)

    def list_memberships(self, project_id: str) -> list[ProjectMember]:
        stmt = (
            select(ProjectMember)
            .options(selectinload(ProjectMember.member))
            .where(ProjectMember.project_id == project_id)
            .order_by(ProjectMember.created_at.asc())
        )
        return list(self.db.scalars(stmt))

    def list_project_ids_for_member(
        self, member_id: str, *, workspace_ids: set[str] | None = None
    ) -> set[str]:
        if workspace_ids is not None and not workspace_ids:
            return set()
        stmt = (
            select(ProjectMember.project_id)
            .join(Project, Project.id == ProjectMember.project_id)
            .where(ProjectMember.member_id == member_id)
        )
        if workspace_ids is not None:
            stmt = stmt.where(Project.workspace_id.in_(workspace_ids))
        return set(self.db.scalars(stmt))

    def remove_member_from_workspace_projects(
        self, workspace_id: str, member_id: str
    ) -> None:
        proj_ids = self.list_ids_by_workspace(workspace_id)
        if not proj_ids:
            return
        self.db.execute(
            delete(ProjectMember).where(
                ProjectMember.project_id.in_(proj_ids),
                ProjectMember.member_id == member_id,
            )
        )

    def list_ids_by_workspace(self, workspace_id: str) -> set[str]:
        return set(self.db.scalars(select(Project.id).where(Project.workspace_id == workspace_id)))

    def list_with_workspace(self, project_ids: set[str]) -> list[Project]:
        """Batch-load projects with parent workspace only (without loading tasks)."""
        if not project_ids:
            return []
        stmt = (
            select(Project)
            .options(selectinload(Project.workspace))
            .where(Project.id.in_(project_ids))
        )
        return list(self.db.scalars(stmt))

    def list_with_workspace_and_tasks(self, project_ids: set[str]) -> list[Project]:
        """Batch-load projects with parent workspace and tasks in one query pass."""
        if not project_ids:
            return []
        stmt = (
            select(Project)
            .options(
                selectinload(Project.workspace),
                selectinload(Project.tasks),
            )
            .where(Project.id.in_(project_ids))
        )
        return list(self.db.scalars(stmt))

    def list_memberships_for_projects(self, project_ids: set[str]) -> list[ProjectMember]:
        """Batch-load ProjectMember rows with Member identities for authorized projects."""
        if not project_ids:
            return []
        stmt = (
            select(ProjectMember)
            .options(selectinload(ProjectMember.member))
            .where(ProjectMember.project_id.in_(project_ids))
            .order_by(ProjectMember.created_at.asc())
        )
        return list(self.db.scalars(stmt))

    def list_ids_by_workspaces(self, workspace_ids: set[str]) -> set[str]:
        if not workspace_ids:
            return set()
        return set(self.db.scalars(select(Project.id).where(Project.workspace_id.in_(workspace_ids))))
