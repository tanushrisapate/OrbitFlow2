from app.core.exceptions import BadRequestError, NotFoundError
from app.models import Member, WorkspaceMember
from app.repositories import MemberRepository, TaskRepository, WorkspaceRepository
from app.schemas import MemberCreate, MemberRole, MemberUpdate
from app.seed import DEFAULT_OWNER_ID, get_initials, make_id
from app.services.activity_service import ActivityService
from app.services.authorization_service import (
    WORKSPACE_MANAGE_ROLES,
    AuthorizationService,
    require_actor_authz,
    select_project_replacement_assignee,
)


class MemberService:
    """Business logic for team member CRUD, email uniqueness, and task reassignment."""

    def __init__(
        self,
        member_repo: MemberRepository,
        workspace_repo: WorkspaceRepository,
        task_repo: TaskRepository,
        activity_service: ActivityService,
        authz: AuthorizationService | None = None,
    ) -> None:
        self.member_repo = member_repo
        self.workspace_repo = workspace_repo
        self.task_repo = task_repo
        self.activity_service = activity_service
        self.authz = authz

    def list_members(
        self,
        *,
        role: MemberRole | None = None,
        q: str | None = None,
        actor_member_id: str | None = None,
    ) -> list[Member]:
        """List accessible team members with optional role and search filters."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="list members"
        )
        member_ids = authz.get_accessible_member_ids(actor_id)
        return self.member_repo.list_all(role=role, q=q, member_ids=member_ids)

    def get_member(
        self, member_id: str, *, actor_member_id: str | None = None
    ) -> Member:
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="view this member"
        )
        return authz.require_member_view_access(member_id, actor_id)

    def create_member(
        self, payload: MemberCreate, *, actor_member_id: str | None = None
    ) -> Member:
        """Create a member, validate unique email, assign workspaces, and log activity."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="create members"
        )
        unique_ws_ids = list(dict.fromkeys(payload.workspace_ids))
        authz.require_any_admin_workspace(actor_id)

        workspaces = (
            self.workspace_repo.list_by_ids(unique_ws_ids, with_members=True)
            if unique_ws_ids
            else []
        )
        if unique_ws_ids and len(workspaces) != len(unique_ws_ids):
            raise NotFoundError("One or more workspaces not found.")

        for ws_id in unique_ws_ids:
            authz.require_workspace_access(
                ws_id, actor_id, allowed_roles=WORKSPACE_MANAGE_ROLES
            )

        clean_email = str(payload.email).strip().lower()
        existing_member = self.member_repo.get_by_email(clean_email)
        if existing_member is not None:
            visible_ids = authz.get_accessible_member_ids(actor_id)
            if existing_member.id not in visible_ids:
                raise BadRequestError(
                    "Unable to add this member directly. Please send a workspace invitation instead."
                )
            raise BadRequestError("A team member with this email already exists.")
        if (
            authz.user_repo is not None
            and authz.user_repo.get_by_email(clean_email) is not None
        ):
            raise BadRequestError(
                "Unable to add this member directly. Please send a workspace invitation instead."
            )

        count = self.member_repo.count()
        member = Member(
            id=make_id("m"),
            name=payload.name,
            initials=get_initials(payload.name),
            email=clean_email,
            role=payload.role,
            palette_index=count % 6,
        )
        self.member_repo.add(member)

        for ws in workspaces:
            existing_ids = {wm.member_id for wm in ws.memberships}
            if member.id not in existing_ids:
                ws.memberships.append(
                    WorkspaceMember(
                        workspace_id=ws.id,
                        member_id=member.id,
                        member=member,
                        role=payload.role,
                    )
                )

        if hasattr(self.member_repo, "db"):
            self.member_repo.db.flush()

        if workspaces:
            for ws in workspaces:
                self.activity_service.record_activity(
                    activity_type="member",
                    actor_id=actor_id,
                    workspace_id=ws.id,
                    message=f"added {member.name} as {payload.role}",
                    detail=ws.name,
                )
        else:
            self.activity_service.record_activity(
                activity_type="member",
                actor_id=actor_id,
                workspace_id=None,
                project_id=None,
                message=f"added {member.name} as {payload.role}",
                detail=None,
            )
        self.member_repo.commit()
        self.member_repo.refresh(member)
        return member

    def update_member(
        self,
        member_id: str,
        payload: MemberUpdate,
        *,
        actor_member_id: str | None = None,
    ) -> Member:
        """Update member profile/role and keep initials and email uniqueness valid."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="update members"
        )
        member = authz.require_member_manage_access(member_id, actor_id)

        if payload.email is not None:
            clean_email = str(payload.email).strip().lower()
            existing_member = self.member_repo.get_by_email(
                clean_email, exclude_member_id=member_id
            )
            if existing_member is not None:
                visible_ids = authz.get_accessible_member_ids(actor_id)
                if existing_member.id not in visible_ids:
                    raise BadRequestError("Unable to update member email.")
                raise BadRequestError("A team member with this email already exists.")
            if authz.user_repo is not None:
                existing_user = authz.user_repo.get_by_email(clean_email)
                if existing_user is not None and existing_user.member_id != member_id:
                    raise BadRequestError("Unable to update member email.")
            member.email = clean_email

        if payload.name is not None:
            member.name = payload.name
            member.initials = get_initials(payload.name)

        if payload.role is not None:
            member.role = payload.role

        self.member_repo.commit()
        self.member_repo.refresh(member)
        return member

    def delete_member(
        self, member_id: str, *, actor_member_id: str | None = None
    ) -> None:
        """Remove a non-owner member and reassign their tasks safely within their workspaces/projects."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="delete members"
        )
        if member_id == actor_id:
            if member_id == DEFAULT_OWNER_ID or self.workspace_repo.is_owner_of_any_workspace(member_id):
                raise BadRequestError("Cannot remove the workspace owner.")
            raise BadRequestError("Cannot delete your own member profile.")

        member = authz.require_member_manage_access(member_id, actor_id)

        if member_id == DEFAULT_OWNER_ID or self.workspace_repo.is_owner_of_any_workspace(member_id):
            raise BadRequestError("Cannot remove the workspace owner.")

        target_ws_ids = self.workspace_repo.list_workspace_ids_for_member(member_id)
        actor_ws_ids = self.workspace_repo.list_workspace_ids_for_member(actor_id)
        scoped_ws_ids = sorted(target_ws_ids & actor_ws_ids)

        for ws_id in target_ws_ids:
            ws = self.workspace_repo.get_by_id(ws_id)
            ws_proj_ids = authz.project_repo.list_ids_by_workspace(ws_id)
            for proj_id in ws_proj_ids:
                memberships = authz.project_repo.list_memberships(proj_id)
                fallback_id = select_project_replacement_assignee(
                    memberships,
                    member_id,
                    workspace_owner_id=ws.owner_id if ws is not None else None,
                )
                self.task_repo.reassign_assignee(
                    member_id, fallback_id, project_ids={proj_id}
                )

        member_name = member.name
        self.member_repo.delete(member)
        if hasattr(self.member_repo, "db"):
            self.member_repo.db.flush()
        if scoped_ws_ids:
            for ws_id in scoped_ws_ids:
                self.activity_service.record_activity(
                    activity_type="member",
                    actor_id=actor_id,
                    workspace_id=ws_id,
                    message="removed team member",
                    detail=member_name,
                )
        else:
            self.activity_service.record_activity(
                activity_type="member",
                actor_id=actor_id,
                workspace_id=None,
                project_id=None,
                message="removed team member",
                detail=member_name,
            )
        self.member_repo.commit()
