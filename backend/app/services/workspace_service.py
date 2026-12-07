from typing import Literal

from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.models import Member, User, Workspace, WorkspaceMember
from app.repositories import MemberRepository, ProjectRepository, TaskRepository, WorkspaceRepository
from app.schemas import (
    WorkspaceCreate,
    WorkspaceMemberInviteRequest,
    WorkspaceMemberLookupRequest,
    WorkspaceMemberLookupResponse,
    WorkspaceMemberResponse,
    WorkspaceMemberRoleUpdate,
    WorkspaceUpdate,
)
from app.seed import make_id
from app.services.activity_service import ActivityService
from app.services.authorization_service import (
    WORKSPACE_DELETE_ROLES,
    WORKSPACE_MANAGE_ROLES,
    AuthorizationService,
    require_actor_authz,
    select_project_replacement_assignee,
)
from app.services.email_service import EmailService

WorkspaceSortBy = Literal["recent", "name"]
SortOrder = Literal["asc", "desc"]


class WorkspaceService:
    """Business logic for Workspace CRUD, membership, roles, and cascade cleanup."""

    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        project_repo: ProjectRepository,
        activity_service: ActivityService,
        authz: AuthorizationService | None = None,
        member_repo: MemberRepository | None = None,
        task_repo: TaskRepository | None = None,
        email_service: EmailService | None = None,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.project_repo = project_repo
        self.activity_service = activity_service
        self.authz = authz
        self.member_repo = member_repo
        self.task_repo = task_repo
        self.email_service = email_service

    def list_workspaces(
        self,
        *,
        q: str | None = None,
        sort_by: WorkspaceSortBy = "recent",
        sort_order: SortOrder | None = None,
        actor_member_id: str | None = None,
    ) -> list[Workspace]:
        """List accessible workspaces with optional search and sorting."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="list workspaces"
        )
        authz.get_accessible_workspace_ids(actor_id)
        resolved_order = sort_order or ("asc" if sort_by == "name" else "desc")
        return self.workspace_repo.list_all(
            q=q,
            sort_by=sort_by,
            sort_order=resolved_order,
            member_id=actor_id,
        )

    def get_workspace(
        self, workspace_id: str, *, actor_member_id: str | None = None
    ) -> Workspace:
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="view this workspace"
        )
        ws, _ = authz.require_workspace_access(
            workspace_id, actor_id, with_members=True
        )
        return ws

    def _validate_no_nonconsenting_additions(
        self,
        member_ids: list[str],
        actor_member_id: str,
        *,
        allowed_existing_ids: set[str] | None = None,
    ) -> None:
        allowed = set(allowed_existing_ids or set())
        allowed.add(actor_member_id)
        for mid in member_ids:
            if mid not in allowed:
                raise ForbiddenError(
                    "Add members individually through the workspace Members section using their registered email."
                )

    def _reassign_workspace_tasks_from_removed_member(
        self,
        ws: Workspace,
        target_member_id: str,
        actor_member_id: str | None,
    ) -> None:
        if self.task_repo is None or not hasattr(self.project_repo, "list_ids_by_workspace"):
            return
        ws_proj_ids = self.project_repo.list_ids_by_workspace(ws.id)
        for proj_id in ws_proj_ids:
            memberships = (
                self.project_repo.list_memberships(proj_id)
                if hasattr(self.project_repo, "list_memberships")
                else []
            )
            fallback_id = select_project_replacement_assignee(
                memberships,
                target_member_id,
                workspace_owner_id=ws.owner_id,
            )
            self.task_repo.reassign_assignee(
                target_member_id, fallback_id, project_ids={proj_id}
            )

    def create_workspace(
        self, payload: WorkspaceCreate, *, actor_member_id: str | None = None
    ) -> Workspace:
        """Create a workspace owned by the authenticated actor and log activity."""
        actor_id, _ = require_actor_authz(
            actor_member_id, self.authz, action="create a workspace"
        )
        requested_ids = list(dict.fromkeys(payload.member_ids))
        if actor_id not in requested_ids:
            requested_ids.insert(0, actor_id)

        members = self.activity_service.resolve_members(requested_ids)
        self._validate_no_nonconsenting_additions([m.id for m in members], actor_id)
        owner_id = actor_id

        ws_id = make_id("ws")
        memberships = [
            WorkspaceMember(
                workspace_id=ws_id,
                member_id=member.id,
                member=member,
                role="Owner" if member.id == owner_id else "Member",
            )
            for member in members
        ]
        ws = Workspace(
            id=ws_id,
            owner_id=owner_id,
            name=payload.name,
            description=payload.description.strip() or "Team collaboration workspace.",
            theme_id=payload.theme_id,
            memberships=memberships,
        )
        self.workspace_repo.add(ws)
        if hasattr(self.workspace_repo, "db"):
            self.workspace_repo.db.flush()
        self.activity_service.record_activity(
            activity_type="create",
            actor_id=owner_id,
            workspace_id=ws.id,
            message="created a new workspace",
            detail=ws.name,
        )
        self.workspace_repo.commit()
        self.workspace_repo.refresh(ws)
        return ws

    def update_workspace(
        self,
        workspace_id: str,
        payload: WorkspaceUpdate,
        *,
        actor_member_id: str | None = None,
    ) -> Workspace:
        """Update workspace fields and membership (Owner/Admin only)."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="update this workspace"
        )
        ws, _ = authz.require_workspace_access(
            workspace_id,
            actor_id,
            allowed_roles=WORKSPACE_MANAGE_ROLES,
            with_members=True,
        )

        if payload.name is not None:
            ws.name = payload.name
        if payload.description is not None:
            ws.description = payload.description.strip()
        if payload.theme_id is not None:
            ws.theme_id = payload.theme_id
        if payload.member_ids is not None:
            resolved = self.activity_service.resolve_members(payload.member_ids)
            resolved_ids = {m.id for m in resolved}
            if ws.owner_id is not None and ws.owner_id not in resolved_ids:
                raise BadRequestError("Cannot remove the workspace owner from workspace members.")

            existing_by_member = {wm.member_id: wm for wm in ws.memberships}
            self._validate_no_nonconsenting_additions(
                [m.id for m in resolved],
                actor_id,
                allowed_existing_ids=set(existing_by_member.keys()),
            )
            for wm in list(ws.memberships):
                if wm.member_id not in resolved_ids:
                    self._reassign_workspace_tasks_from_removed_member(
                        ws, wm.member_id, actor_id
                    )
                    if hasattr(self.project_repo, "remove_member_from_workspace_projects"):
                        self.project_repo.remove_member_from_workspace_projects(
                            ws.id, wm.member_id
                        )
                    removed_name = wm.member.name if wm.member is not None else wm.member_id
                    ws.memberships.remove(wm)
                    self.activity_service.record_activity(
                        activity_type="member",
                        actor_id=actor_id,
                        workspace_id=ws.id,
                        message=f"removed {removed_name} from workspace",
                        detail=ws.name,
                    )

        self.workspace_repo.commit()
        self.workspace_repo.refresh(ws)
        return ws

    def delete_workspace(
        self, workspace_id: str, *, actor_member_id: str | None = None
    ) -> None:
        """Delete a workspace (Owner only), cascading to projects, tasks, and notifications."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="delete this workspace"
        )
        ws, _ = authz.require_workspace_access(
            workspace_id,
            actor_id,
            allowed_roles=WORKSPACE_DELETE_ROLES,
        )

        removed_project_ids = self.project_repo.list_ids_by_workspace(workspace_id)
        self.activity_service.delete_project_notifications(removed_project_ids)
        if hasattr(self.activity_service, "delete_project_activities"):
            self.activity_service.delete_project_activities(removed_project_ids)
        if hasattr(self.activity_service, "delete_workspace_activities"):
            self.activity_service.delete_workspace_activities(workspace_id)
        ws_name = ws.name
        self.workspace_repo.delete(ws)
        if hasattr(self.workspace_repo, "db"):
            self.workspace_repo.db.flush()
        self.activity_service.record_activity(
            activity_type="update",
            actor_id=actor_id,
            workspace_id=None,
            project_id=None,
            message="removed workspace",
            detail=ws_name,
        )
        self.workspace_repo.commit()

    def list_workspace_members(
        self, workspace_id: str, *, actor_member_id: str | None = None
    ) -> list[WorkspaceMemberResponse]:
        """List members and their per-workspace roles."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="list workspace members"
        )
        ws, _ = authz.require_workspace_access(workspace_id, actor_id)
        memberships = self.workspace_repo.list_memberships(workspace_id)
        return [self._to_member_response(ws, wm) for wm in memberships]

    def _resolve_registered_account(
        self,
        authz: AuthorizationService,
        *,
        email: str | None = None,
        member_id: str | None = None,
    ) -> tuple[User | None, Member | None, str]:
        """Resolve an active, verified OrbitFlow account and linked Member without creating placeholders."""
        user_repo = getattr(authz, "user_repo", None)
        if user_repo is None or self.member_repo is None:
            return None, None, "Account lookup service is unavailable."

        clean_email = str(email).strip().lower() if email is not None else ""
        user: User | None = None
        if clean_email:
            user = user_repo.get_by_email(clean_email)
        elif member_id:
            user = user_repo.get_by_member_id(member_id)

        if user is None or not user.is_active:
            return (
                None,
                None,
                "No OrbitFlow account was found for that email. Ask the user to register for OrbitFlow first.",
            )
        if not user.is_verified or not user.member_id:
            return (
                user,
                None,
                "This OrbitFlow account must complete email verification before joining a workspace.",
            )

        member = self.member_repo.get_by_id(user.member_id)
        if member is None:
            return (
                None,
                None,
                "No OrbitFlow account was found for that email. Ask the user to register for OrbitFlow first.",
            )
        return user, member, ""

    def lookup_workspace_member(
        self,
        workspace_id: str,
        payload: WorkspaceMemberLookupRequest,
        *,
        actor_member_id: str | None = None,
    ) -> WorkspaceMemberLookupResponse:
        """Check whether an email belongs to an existing registered OrbitFlow account."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="look up workspace members"
        )
        ws, _ = authz.require_workspace_access(
            workspace_id, actor_id, allowed_roles=WORKSPACE_MANAGE_ROLES
        )

        clean_email = str(payload.email).strip().lower()
        user, member, status_msg = self._resolve_registered_account(
            authz, email=clean_email
        )
        if user is None:
            return WorkspaceMemberLookupResponse(
                found=False,
                email=clean_email,
                already_member=False,
                verified=True,
                message=status_msg,
            )
        if member is None:
            return WorkspaceMemberLookupResponse(
                found=False,
                email=user.email,
                already_member=False,
                verified=False,
                message=status_msg,
            )

        already_member = self.workspace_repo.get_membership(ws.id, member.id) is not None
        return WorkspaceMemberLookupResponse(
            found=True,
            email=user.email,
            member_id=member.id,
            name=user.full_name,
            initials=member.initials,
            palette_index=member.palette_index,
            already_member=already_member,
            verified=True,
            message=(
                "This user is already a member of this workspace."
                if already_member
                else "OrbitFlow account found. Ready to add as Member."
            ),
        )

    def add_workspace_member(
        self,
        workspace_id: str,
        payload: WorkspaceMemberInviteRequest,
        *,
        actor_member_id: str | None = None,
    ) -> WorkspaceMemberResponse:
        """Add an existing verified OrbitFlow user to a workspace (Member role by default)."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="add workspace members"
        )
        ws, _ = authz.require_workspace_access(
            workspace_id, actor_id, allowed_roles=WORKSPACE_MANAGE_ROLES
        )

        user, member, status_msg = self._resolve_registered_account(
            authz,
            email=str(payload.email) if payload.email is not None else None,
            member_id=payload.member_id,
        )
        if user is None:
            raise NotFoundError(status_msg)
        if member is None:
            raise BadRequestError(status_msg)

        if self.workspace_repo.get_membership(ws.id, member.id) is not None:
            raise ConflictError("User is already a member of this workspace.")

        wm = WorkspaceMember(
            workspace_id=ws.id,
            member_id=member.id,
            member=member,
            role=payload.role,
        )
        self.workspace_repo.add(wm)
        self.activity_service.record_activity(
            activity_type="member",
            actor_id=actor_id,
            workspace_id=ws.id,
            message=f"added {member.name} to workspace as {payload.role}",
            detail=ws.name,
        )
        if hasattr(self.activity_service, "notify_recipients"):
            actor_name = self.activity_service.get_actor_name(actor_id)
            self.activity_service.notify_recipients(
                recipient_ids=[member.id],
                actor_id=actor_id,
                title=f'{actor_name} added you to "{ws.name}" as {payload.role}',
                target_tab="workspaces",
                project_id=None,
            )
        self.workspace_repo.commit()
        self.workspace_repo.refresh(wm)
        return self._to_member_response(ws, wm)

    def invite_workspace_member(
        self,
        workspace_id: str,
        payload: WorkspaceMemberInviteRequest,
        *,
        actor_member_id: str | None = None,
    ) -> WorkspaceMemberResponse:
        return self.add_workspace_member(
            workspace_id, payload, actor_member_id=actor_member_id
        )

    def update_workspace_member_role(
        self,
        workspace_id: str,
        target_member_id: str,
        payload: WorkspaceMemberRoleUpdate,
        *,
        actor_member_id: str | None = None,
    ) -> WorkspaceMemberResponse:
        """Update a non-owner workspace member's role (Owner/Admin only)."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="update workspace member roles"
        )
        ws, _ = authz.require_workspace_access(
            workspace_id, actor_id, allowed_roles=WORKSPACE_MANAGE_ROLES
        )

        if ws.owner_id == target_member_id:
            raise BadRequestError("Cannot change the workspace owner's role.")

        wm = self.workspace_repo.get_membership(workspace_id, target_member_id)
        if wm is None:
            raise NotFoundError("Workspace member not found.")

        wm.role = payload.role
        self.workspace_repo.commit()
        self.workspace_repo.refresh(wm)
        return self._to_member_response(ws, wm)

    def remove_workspace_member(
        self,
        workspace_id: str,
        target_member_id: str,
        *,
        actor_member_id: str | None = None,
    ) -> None:
        """Remove a non-owner member from a workspace (Owner/Admin only)."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="remove workspace members"
        )
        ws, _ = authz.require_workspace_access(
            workspace_id, actor_id, allowed_roles=WORKSPACE_MANAGE_ROLES
        )

        if ws.owner_id == target_member_id:
            raise BadRequestError("Cannot remove the workspace owner.")

        wm = self.workspace_repo.get_membership(workspace_id, target_member_id)
        if wm is None:
            raise NotFoundError("Workspace member not found.")

        member_name = wm.member.name if wm.member is not None else target_member_id
        self._reassign_workspace_tasks_from_removed_member(
            ws, target_member_id, actor_id
        )
        if hasattr(self.project_repo, "remove_member_from_workspace_projects"):
            self.project_repo.remove_member_from_workspace_projects(
                workspace_id, target_member_id
            )
        self.workspace_repo.delete(wm)
        self.activity_service.record_activity(
            activity_type="member",
            actor_id=actor_id,
            workspace_id=ws.id,
            message=f"removed {member_name} from workspace",
            detail=ws.name,
        )
        self.workspace_repo.commit()

    def _to_member_response(
        self, ws: Workspace, wm: WorkspaceMember
    ) -> WorkspaceMemberResponse:
        role = "Owner" if ws.owner_id == wm.member_id else wm.role
        member = wm.member
        return WorkspaceMemberResponse(
            workspace_id=wm.workspace_id,
            member_id=wm.member_id,
            role=role,
            name=member.name if member else "",
            initials=member.initials if member else "",
            email=member.email if member else "",
            palette_index=member.palette_index if member else 0,
            joined_at=wm.created_at,
        )
