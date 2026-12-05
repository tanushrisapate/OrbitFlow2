from typing import Literal

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models import Workspace, WorkspaceMember
from app.repositories import MemberRepository, ProjectRepository, WorkspaceRepository
from app.schemas import (
    WorkspaceCreate,
    WorkspaceMemberInviteRequest,
    WorkspaceMemberResponse,
    WorkspaceMemberRoleUpdate,
    WorkspaceUpdate,
)
from app.seed import DEFAULT_OWNER_ID, make_id
from app.services.activity_service import ActivityService
from app.services.authorization_service import (
    WORKSPACE_DELETE_ROLES,
    WORKSPACE_MANAGE_ROLES,
    AuthorizationService,
)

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
    ) -> None:
        self.workspace_repo = workspace_repo
        self.project_repo = project_repo
        self.activity_service = activity_service
        self.authz = authz
        self.member_repo = member_repo

    def list_workspaces(
        self,
        *,
        q: str | None = None,
        sort_by: WorkspaceSortBy = "recent",
        sort_order: SortOrder | None = None,
        actor_member_id: str | None = None,
    ) -> list[Workspace]:
        """List accessible workspaces with optional search and sorting."""
        resolved_order = sort_order or ("asc" if sort_by == "name" else "desc")
        return self.workspace_repo.list_all(
            q=q,
            sort_by=sort_by,
            sort_order=resolved_order,
            member_id=actor_member_id,
        )

    def get_workspace(
        self, workspace_id: str, *, actor_member_id: str | None = None
    ) -> Workspace:
        if actor_member_id is not None and self.authz is not None:
            ws, _ = self.authz.require_workspace_access(
                workspace_id, actor_member_id, with_members=True
            )
            return ws
        ws = self.workspace_repo.get_by_id(workspace_id, with_members=True)
        if ws is None:
            raise NotFoundError("Workspace not found.")
        return ws

    def create_workspace(
        self, payload: WorkspaceCreate, *, actor_member_id: str | None = None
    ) -> Workspace:
        """Create a workspace, assign owner & members, and log activity."""
        requested_ids = list(dict.fromkeys(payload.member_ids))
        if actor_member_id and actor_member_id not in requested_ids:
            requested_ids.insert(0, actor_member_id)

        members = self.activity_service.resolve_members(
            requested_ids, fallback_default=True
        )
        owner_id = actor_member_id or (members[0].id if members else DEFAULT_OWNER_ID)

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
        self.activity_service.record_activity(
            activity_type="create",
            actor_id=owner_id,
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
        if actor_member_id is not None and self.authz is not None:
            ws, _ = self.authz.require_workspace_access(
                workspace_id,
                actor_member_id,
                allowed_roles=WORKSPACE_MANAGE_ROLES,
                with_members=True,
            )
        else:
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
            resolved = self.activity_service.resolve_members(payload.member_ids)
            resolved_ids = {m.id for m in resolved}
            if ws.owner_id is not None and ws.owner_id not in resolved_ids:
                raise BadRequestError("Cannot remove the workspace owner from workspace members.")

            existing_by_member = {wm.member_id: wm for wm in ws.memberships}
            for wm in list(ws.memberships):
                if wm.member_id not in resolved_ids:
                    if hasattr(self.project_repo, "remove_member_from_workspace_projects"):
                        self.project_repo.remove_member_from_workspace_projects(
                            ws.id, wm.member_id
                        )
                    ws.memberships.remove(wm)
            for member in resolved:
                if member.id not in existing_by_member:
                    ws.memberships.append(
                        WorkspaceMember(
                            workspace_id=ws.id,
                            member_id=member.id,
                            member=member,
                            role="Owner" if member.id == ws.owner_id else "Member",
                        )
                    )

        self.workspace_repo.commit()
        self.workspace_repo.refresh(ws)
        return ws

    def delete_workspace(
        self, workspace_id: str, *, actor_member_id: str | None = None
    ) -> None:
        """Delete a workspace (Owner only), cascading to projects, tasks, and notifications."""
        if actor_member_id is not None and self.authz is not None:
            ws, _ = self.authz.require_workspace_access(
                workspace_id,
                actor_member_id,
                allowed_roles=WORKSPACE_DELETE_ROLES,
            )
        else:
            ws = self.workspace_repo.get_by_id(workspace_id)
            if ws is None:
                raise NotFoundError("Workspace not found.")

        removed_project_ids = self.project_repo.list_ids_by_workspace(workspace_id)
        self.activity_service.delete_project_notifications(removed_project_ids)
        ws_name = ws.name
        self.workspace_repo.delete(ws)
        self.activity_service.record_activity(
            activity_type="update",
            actor_id=actor_member_id or DEFAULT_OWNER_ID,
            message="removed workspace",
            detail=ws_name,
        )
        self.workspace_repo.commit()

    def list_workspace_members(
        self, workspace_id: str, *, actor_member_id: str | None = None
    ) -> list[WorkspaceMemberResponse]:
        """List members and their per-workspace roles."""
        if actor_member_id is not None and self.authz is not None:
            ws, _ = self.authz.require_workspace_access(workspace_id, actor_member_id)
        else:
            ws = self.workspace_repo.get_by_id(workspace_id)
            if ws is None:
                raise NotFoundError("Workspace not found.")

        memberships = self.workspace_repo.list_memberships(workspace_id)
        return [self._to_member_response(ws, wm) for wm in memberships]

    def invite_workspace_member(
        self,
        workspace_id: str,
        payload: WorkspaceMemberInviteRequest,
        *,
        actor_member_id: str | None = None,
    ) -> WorkspaceMemberResponse:
        """Invite an existing member into a workspace with Admin or Member role."""
        if actor_member_id is not None and self.authz is not None:
            ws, _ = self.authz.require_workspace_access(
                workspace_id, actor_member_id, allowed_roles=WORKSPACE_MANAGE_ROLES
            )
        else:
            ws = self.workspace_repo.get_by_id(workspace_id)
            if ws is None:
                raise NotFoundError("Workspace not found.")

        member = self.member_repo.get_by_id(payload.member_id) if self.member_repo else None
        if member is None:
            raise NotFoundError("Member not found.")

        if self.workspace_repo.get_membership(workspace_id, member.id) is not None:
            raise ConflictError("Member already belongs to this workspace.")

        wm = WorkspaceMember(
            workspace_id=workspace_id,
            member_id=member.id,
            member=member,
            role=payload.role,
        )
        self.workspace_repo.add(wm)
        self.activity_service.record_activity(
            activity_type="member",
            actor_id=actor_member_id or DEFAULT_OWNER_ID,
            message=f"added {member.name} to workspace as {payload.role}",
            detail=ws.name,
        )
        self.workspace_repo.commit()
        self.workspace_repo.refresh(wm)
        return self._to_member_response(ws, wm)

    def update_workspace_member_role(
        self,
        workspace_id: str,
        target_member_id: str,
        payload: WorkspaceMemberRoleUpdate,
        *,
        actor_member_id: str | None = None,
    ) -> WorkspaceMemberResponse:
        """Update a non-owner workspace member's role (Owner/Admin only)."""
        if actor_member_id is not None and self.authz is not None:
            ws, _ = self.authz.require_workspace_access(
                workspace_id, actor_member_id, allowed_roles=WORKSPACE_MANAGE_ROLES
            )
        else:
            ws = self.workspace_repo.get_by_id(workspace_id)
            if ws is None:
                raise NotFoundError("Workspace not found.")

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
        if actor_member_id is not None and self.authz is not None:
            ws, _ = self.authz.require_workspace_access(
                workspace_id, actor_member_id, allowed_roles=WORKSPACE_MANAGE_ROLES
            )
        else:
            ws = self.workspace_repo.get_by_id(workspace_id)
            if ws is None:
                raise NotFoundError("Workspace not found.")

        if ws.owner_id == target_member_id:
            raise BadRequestError("Cannot remove the workspace owner.")

        wm = self.workspace_repo.get_membership(workspace_id, target_member_id)
        if wm is None:
            raise NotFoundError("Workspace member not found.")

        member_name = wm.member.name if wm.member is not None else target_member_id
        if hasattr(self.project_repo, "remove_member_from_workspace_projects"):
            self.project_repo.remove_member_from_workspace_projects(
                workspace_id, target_member_id
            )
        self.workspace_repo.delete(wm)
        self.activity_service.record_activity(
            activity_type="member",
            actor_id=actor_member_id or DEFAULT_OWNER_ID,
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
