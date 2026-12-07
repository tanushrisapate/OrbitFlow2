from sqlalchemy import or_, select, update
from sqlalchemy.orm import selectinload

from app.models import Project, Task
from app.repositories.base import BaseRepository


class TaskRepository(BaseRepository):
    """Data-access operations for Task records."""

    def list_all(
        self,
        *,
        project_id: str | None = None,
        project_ids: set[str] | None = None,
        status: str | None = None,
        priority: str | None = None,
        assignee_id: str | None = None,
        q: str | None = None,
    ) -> list[Task]:
        if project_ids is not None and not project_ids:
            return []
        stmt = select(Task).options(selectinload(Task.comments))
        if project_ids is not None:
            stmt = stmt.where(Task.project_id.in_(project_ids))
        if project_id:
            stmt = stmt.where(Task.project_id == project_id)
        if status:
            stmt = stmt.where(Task.status == status)
        if priority:
            stmt = stmt.where(Task.priority == priority)
        if assignee_id:
            stmt = stmt.where(Task.assignee_id == assignee_id)
        if q and q.strip():
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(or_(Task.title.ilike(pattern), Task.description.ilike(pattern)))
        return list(self.db.scalars(stmt))

    def list_for_analytics(
        self,
        *,
        project_id: str | None = None,
        project_ids: set[str] | None = None,
    ) -> list[Task]:
        if project_ids is not None and not project_ids:
            return []
        stmt = select(Task)
        if project_ids is not None:
            stmt = stmt.where(Task.project_id.in_(project_ids))
        if project_id and project_id != "all":
            stmt = stmt.where(Task.project_id == project_id)
        return list(self.db.scalars(stmt))

    def list_assigned_tasks_with_context(
        self,
        *,
        assignee_id: str,
        project_ids: set[str],
    ) -> list[Task]:
        """Load tasks assigned to a member with parent project and workspace eager-loaded."""
        if not project_ids:
            return []
        stmt = (
            select(Task)
            .options(selectinload(Task.project).selectinload(Project.workspace))
            .where(Task.assignee_id == assignee_id, Task.project_id.in_(project_ids))
        )
        return list(self.db.scalars(stmt))

    def get_by_id(self, task_id: str, *, with_comments: bool = False) -> Task | None:
        if not with_comments:
            return self.db.get(Task, task_id)
        stmt = select(Task).options(selectinload(Task.comments)).where(Task.id == task_id)
        return self.db.scalar(stmt)

    def reassign_assignee(
        self,
        from_member_id: str,
        to_member_id: str | None,
        *,
        project_ids: set[str] | None = None,
    ) -> None:
        if project_ids is not None and not project_ids:
            return
        stmt = update(Task).where(Task.assignee_id == from_member_id)
        if project_ids is not None:
            stmt = stmt.where(Task.project_id.in_(project_ids))
        self.db.execute(stmt.values(assignee_id=to_member_id))
