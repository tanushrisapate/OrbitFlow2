from app.core.exceptions import ForbiddenError, NotFoundError
from app.models import Member, Project, Task, Workspace, WorkspaceMember
from app.repositories import (
    MemberRepository,
    ProjectRepository,
    TaskRepository,
    UserRepository,
    WorkspaceRepository,
)
from app.seed import DEFAULT_OWNER_ID

WORKSPACE_MANAGE_ROLES = {"Owner", "Admin"}
WORKSPACE_DELETE_ROLES = {"Owner"}

PROJECT_VIEW_ROLES = {"Owner", "Admin", "Member", "Viewer"}
PROJECT_TASK_WRITE_ROLES = {"Owner", "Admin", "Member"}
PROJECT_MANAGE_ROLES = {"Owner", "Admin"}
PROJECT_DELETE_ROLES = {"Owner"}


class AuthorizationService:
    """Centralized workspace-scoped RBAC and data-isolation policy checks."""

    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        project_repo: ProjectRepository,
        task_repo: TaskRepository,
        member_repo: MemberRepository,
        user_repo: UserRepository | None = None,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.project_repo = project_repo
        self.task_repo = task_repo
        self.member_repo = member_repo
        self.user_repo = user_repo

    def get_effective_role(self, workspace: Workspace, membership: WorkspaceMember | None) -> str | None:
        """Resolve a member's effective workspace role, honoring Workspace.owner_id."""
        if membership is None:
            return None
        if workspace.owner_id is not None and membership.member_id == workspace.owner_id:
            return "Owner"
        return membership.role

    def require_workspace_access(
        self,
        workspace_id: str,
        member_id: str,
        *,
        allowed_roles: set[str] | None = None,
        with_members: bool = False,
    ) -> tuple[Workspace, WorkspaceMember]:
        """Verify workspace exists, actor belongs to it, and optionally holds an allowed role."""
        ws = self.workspace_repo.get_by_id(workspace_id, with_members=with_members)
        if ws is None:
            raise NotFoundError("Workspace not found.")

        membership = self.workspace_repo.get_membership(workspace_id, member_id)
        role = self.get_effective_role(ws, membership)
        if role is None or membership is None:
            raise ForbiddenError("You do not have access to this workspace.")

        if allowed_roles is not None and role not in allowed_roles:
            raise ForbiddenError("You do not have permission to perform this action in this workspace.")

        return ws, membership

    def get_accessible_workspace_ids(self, member_id: str) -> set[str]:
        return self.workspace_repo.list_workspace_ids_for_member(member_id)

    def get_accessible_project_ids(
        self, member_id: str, *, workspace_id: str | None = None
    ) -> set[str]:
        if workspace_id is not None:
            self.require_workspace_access(workspace_id, member_id)
            ws_ids = {workspace_id}
        else:
            ws_ids = self.get_accessible_workspace_ids(member_id)
        return self.project_repo.list_project_ids_for_member(member_id, workspace_ids=ws_ids)

    def get_accessible_member_ids(self, member_id: str) -> set[str]:
        ws_ids = self.get_accessible_workspace_ids(member_id)
        visible = self.workspace_repo.list_member_ids_in_workspaces(ws_ids)
        visible.add(member_id)
        return visible

    def require_project_access(
        self,
        project_id: str,
        member_id: str,
        *,
        allowed_roles: set[str] | None = None,
        with_members: bool = False,
    ) -> Project:
        """Verify project exists, actor belongs to parent workspace, and holds required project role."""
        project = self.project_repo.get_by_id(project_id, with_members=with_members)
        if project is None:
            raise NotFoundError("Project not found.")
        self.require_workspace_access(project.workspace_id, member_id)

        membership = self.project_repo.get_membership(project_id, member_id)
        if membership is None:
            raise ForbiddenError("You do not have access to this project.")
        if allowed_roles is not None and membership.role not in allowed_roles:
            raise ForbiddenError("You do not have permission to perform this action in this project.")
        return project

    def require_task_access(
        self,
        task_id: str,
        member_id: str,
        *,
        allowed_roles: set[str] | None = None,
        with_comments: bool = False,
    ) -> tuple[Task, Project]:
        """Verify task exists and actor holds required access in its parent workspace."""
        task = self.task_repo.get_by_id(task_id, with_comments=with_comments)
        if task is None:
            raise NotFoundError("Task not found.")
        project = self.require_project_access(
            task.project_id,
            member_id,
            allowed_roles=allowed_roles,
        )
        return task, project

    def require_any_admin_workspace(self, member_id: str) -> set[str]:
        """Require that actor is Owner or Admin in at least one workspace."""
        admin_ws_ids = self.workspace_repo.list_admin_workspace_ids_for_member(member_id)
        if not admin_ws_ids:
            raise ForbiddenError("Only workspace Owners or Admins can perform this action.")
        return admin_ws_ids

    def require_demo_reset_access(self, member_id: str) -> None:
        """Require that actor is the demo owner or owns at least one workspace."""
        if member_id == DEFAULT_OWNER_ID:
            return
        if not self.workspace_repo.is_owner_of_any_workspace(member_id):
            raise ForbiddenError("Only workspace Owners can reset demo data.")

    def require_member_view_access(self, target_member_id: str, actor_member_id: str) -> Member:
        """Verify target member exists and shares a workspace with actor."""
        member = self.member_repo.get_by_id(target_member_id)
        if member is None:
            raise NotFoundError("Member not found.")
        if target_member_id == actor_member_id:
            return member
        visible_ids = self.get_accessible_member_ids(actor_member_id)
        if target_member_id not in visible_ids:
            raise ForbiddenError("You do not have access to this member.")
        return member

    def require_member_manage_access(self, target_member_id: str, actor_member_id: str) -> Member:
        """Verify actor is Owner/Admin in a shared workspace with target member."""
        member = self.member_repo.get_by_id(target_member_id)
        if member is None:
            raise NotFoundError("Member not found.")

        admin_ws_ids = self.require_any_admin_workspace(actor_member_id)
        target_ws_ids = self.workspace_repo.list_workspace_ids_for_member(target_member_id)
        if not (admin_ws_ids & target_ws_ids):
            linked_user = (
                self.user_repo.get_by_member_id(target_member_id)
                if self.user_repo is not None
                else None
            )
            if target_ws_ids or linked_user is not None:
                raise ForbiddenError("You do not have permission to manage this member.")
        return member
