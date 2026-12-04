from typing import Literal

from app.core.exceptions import NotFoundError
from app.models import Project, Task
from app.repositories import ProjectRepository, WorkspaceRepository
from app.schemas import ProjectCreate, ProjectUpdate
from app.seed import DEFAULT_OWNER_ID, make_id, offset_iso_date
from app.services.activity_service import ActivityService
from app.services.authorization_service import WORKSPACE_MANAGE_ROLES, AuthorizationService

ProjectStatusFilter = Literal["active", "completed"]
ProjectSortBy = Literal["recent", "progress", "due", "name"]


def _project_progress(tasks: list[Task]) -> tuple[int, str]:
    if not tasks:
        return 0, "active"
    done = sum(1 for t in tasks if t.status == "done")
    pct = round((done / len(tasks)) * 100)
    status = "completed" if done == len(tasks) else "active"
    return pct, status


class ProjectService:
    """Business logic for Project CRUD, workspace validation, and cascade cleanup."""

    def __init__(
        self,
        project_repo: ProjectRepository,
        workspace_repo: WorkspaceRepository,
        activity_service: ActivityService,
        authz: AuthorizationService | None = None,
    ) -> None:
        self.project_repo = project_repo
        self.workspace_repo = workspace_repo
        self.activity_service = activity_service
        self.authz = authz

    def list_projects(
        self,
        *,
        workspace_id: str | None = None,
        status_filter: ProjectStatusFilter | None = None,
        q: str | None = None,
        sort_by: ProjectSortBy = "recent",
        actor_member_id: str | None = None,
    ) -> list[Project]:
        """List accessible projects with workspace/status filtering, search, and sorting."""
        workspace_ids: set[str] | None = None
        if actor_member_id is not None and self.authz is not None:
            if workspace_id is not None:
                self.authz.require_workspace_access(workspace_id, actor_member_id)
            else:
                workspace_ids = self.authz.get_accessible_workspace_ids(actor_member_id)

        projects = self.project_repo.list_all(
            workspace_id=workspace_id,
            workspace_ids=workspace_ids,
            q=q,
        )

        if status_filter is not None:
            projects = [
                p for p in projects if _project_progress(p.tasks)[1] == status_filter
            ]

        if sort_by == "progress":
            projects.sort(key=lambda p: _project_progress(p.tasks)[0], reverse=True)
        elif sort_by == "due":
            projects.sort(key=lambda p: (p.due_date == "", p.due_date))
        elif sort_by == "name":
            projects.sort(key=lambda p: p.name.lower())
        else:
            projects.sort(key=lambda p: p.created_at, reverse=True)

        return projects

    def get_project(
        self, project_id: str, *, actor_member_id: str | None = None
    ) -> Project:
        if actor_member_id is not None and self.authz is not None:
            return self.authz.require_project_access(
                project_id, actor_member_id, with_members=True
            )
        project = self.project_repo.get_by_id(project_id, with_members=True)
        if project is None:
            raise NotFoundError("Project not found.")
        return project

    def create_project(
        self, payload: ProjectCreate, *, actor_member_id: str | None = None
    ) -> Project:
        """Create a project linked to an existing workspace (Owner/Admin only)."""
        if actor_member_id is not None and self.authz is not None:
            self.authz.require_workspace_access(
                payload.workspace_id,
                actor_member_id,
                allowed_roles=WORKSPACE_MANAGE_ROLES,
            )
        elif self.workspace_repo.get_by_id(payload.workspace_id) is None:
            raise NotFoundError("Workspace not found.")

        requested_members = payload.member_ids or ([actor_member_id] if actor_member_id else [])
        members = self.activity_service.resolve_members(
            requested_members, fallback_default=True
        )
        project = Project(
            id=make_id("proj"),
            workspace_id=payload.workspace_id,
            name=payload.name,
            description=payload.description.strip() or "Project plan and milestones.",
            due_date=offset_iso_date(14) if payload.due_date is None else payload.due_date,
            symbol=payload.symbol,
            variant=payload.variant,
            members=members,
        )
        self.project_repo.add(project)
        self.activity_service.record_activity(
            activity_type="create",
            actor_id=actor_member_id or DEFAULT_OWNER_ID,
            project_id=project.id,
            message="created a new project",
            detail=project.name,
        )
        self.project_repo.commit()
        self.project_repo.refresh(project)
        return project

    def update_project(
        self,
        project_id: str,
        payload: ProjectUpdate,
        *,
        actor_member_id: str | None = None,
    ) -> Project:
        """Update a project and validate workspace permissions/relationships."""
        if actor_member_id is not None and self.authz is not None:
            project = self.authz.require_project_access(
                project_id,
                actor_member_id,
                allowed_roles=WORKSPACE_MANAGE_ROLES,
                with_members=True,
            )
        else:
            project = self.project_repo.get_by_id(project_id, with_members=True)
            if project is None:
                raise NotFoundError("Project not found.")

        if payload.workspace_id is not None:
            if actor_member_id is not None and self.authz is not None:
                self.authz.require_workspace_access(
                    payload.workspace_id,
                    actor_member_id,
                    allowed_roles=WORKSPACE_MANAGE_ROLES,
                )
            elif self.workspace_repo.get_by_id(payload.workspace_id) is None:
                raise NotFoundError("Workspace not found.")
            project.workspace_id = payload.workspace_id
        if payload.name is not None:
            project.name = payload.name
        if payload.description is not None:
            project.description = payload.description.strip()
        if payload.due_date is not None:
            project.due_date = payload.due_date
        if payload.symbol is not None:
            project.symbol = payload.symbol
        if payload.variant is not None:
            project.variant = payload.variant
        if payload.member_ids is not None:
            project.members = self.activity_service.resolve_members(payload.member_ids)

        self.project_repo.commit()
        self.project_repo.refresh(project)
        return project

    def delete_project(
        self, project_id: str, *, actor_member_id: str | None = None
    ) -> None:
        """Delete a project (Owner/Admin only), cascading to tasks and notifications."""
        if actor_member_id is not None and self.authz is not None:
            project = self.authz.require_project_access(
                project_id, actor_member_id, allowed_roles=WORKSPACE_MANAGE_ROLES
            )
        else:
            project = self.project_repo.get_by_id(project_id)
            if project is None:
                raise NotFoundError("Project not found.")

        self.activity_service.delete_project_notifications({project_id})
        proj_name = project.name
        self.project_repo.delete(project)
        self.activity_service.record_activity(
            activity_type="update",
            actor_id=actor_member_id or DEFAULT_OWNER_ID,
            message="deleted project",
            detail=proj_name,
        )
        self.project_repo.commit()
