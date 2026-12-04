from typing import Literal

from app.core.exceptions import NotFoundError
from app.models import Workspace
from app.repositories import ProjectRepository, WorkspaceRepository
from app.schemas import WorkspaceCreate, WorkspaceUpdate
from app.seed import make_id
from app.services.activity_service import ActivityService

WorkspaceSortBy = Literal["recent", "name"]
SortOrder = Literal["asc", "desc"]


class WorkspaceService:
    """Business logic for Workspace CRUD, membership, and cascade cleanup."""

    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        project_repo: ProjectRepository,
        activity_service: ActivityService,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.project_repo = project_repo
        self.activity_service = activity_service

    def list_workspaces(
        self,
        *,
        q: str | None = None,
        sort_by: WorkspaceSortBy = "recent",
        sort_order: SortOrder | None = None,
    ) -> list[Workspace]:
        """List workspaces with optional search and sorting."""
        resolved_order = sort_order or ("asc" if sort_by == "name" else "desc")
        return self.workspace_repo.list_all(q=q, sort_by=sort_by, sort_order=resolved_order)

    def get_workspace(self, workspace_id: str) -> Workspace:
        ws = self.workspace_repo.get_by_id(workspace_id, with_members=True)
        if ws is None:
            raise NotFoundError("Workspace not found.")
        return ws

    def create_workspace(self, payload: WorkspaceCreate) -> Workspace:
        """Create a workspace, assign members, and log activity."""
        members = self.activity_service.resolve_members(
            payload.member_ids, fallback_default=True
        )
        ws = Workspace(
            id=make_id("ws"),
            name=payload.name,
            description=payload.description.strip() or "Team collaboration workspace.",
            theme_id=payload.theme_id,
            members=members,
        )
        self.workspace_repo.add(ws)
        self.activity_service.record_activity(
            activity_type="create",
            message="created a new workspace",
            detail=ws.name,
        )
        self.workspace_repo.commit()
        self.workspace_repo.refresh(ws)
        return ws

    def update_workspace(self, workspace_id: str, payload: WorkspaceUpdate) -> Workspace:
        """Update workspace fields and membership."""
        ws = self.workspace_repo.get_by_id(workspace_id, with_members=True)
        if ws is None:
            raise NotFoundError("Workspace not found.")

        if payload.name is not None:
            ws.name = payload.name
        if payload.description is not None:
            ws.description = payload.description.strip()
        if payload.theme_id is not None:
            ws.theme_id = payload.theme_id
        if payload.member_ids is not None:
            ws.members = self.activity_service.resolve_members(payload.member_ids)

        self.workspace_repo.commit()
        self.workspace_repo.refresh(ws)
        return ws

    def delete_workspace(self, workspace_id: str) -> None:
        """Delete a workspace, cascading to its projects, tasks, and stale notifications."""
        ws = self.workspace_repo.get_by_id(workspace_id)
        if ws is None:
            raise NotFoundError("Workspace not found.")

        removed_project_ids = self.project_repo.list_ids_by_workspace(workspace_id)
        self.activity_service.delete_project_notifications(removed_project_ids)
        ws_name = ws.name
        self.workspace_repo.delete(ws)
        self.activity_service.record_activity(
            activity_type="update",
            message="removed workspace",
            detail=ws_name,
        )
        self.workspace_repo.commit()
