from app.core.exceptions import BadRequestError, NotFoundError
from app.models import Member, WorkspaceMember
from app.repositories import MemberRepository, TaskRepository, WorkspaceRepository
from app.schemas import MemberCreate, MemberRole, MemberUpdate
from app.seed import DEFAULT_OWNER_ID, get_initials, make_id
from app.services.activity_service import ActivityService
from app.services.authorization_service import WORKSPACE_MANAGE_ROLES, AuthorizationService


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
        member_ids: set[str] | None = None
        if actor_member_id is not None and self.authz is not None:
            member_ids = self.authz.get_accessible_member_ids(actor_member_id)
        return self.member_repo.list_all(role=role, q=q, member_ids=member_ids)

    def get_member(
        self, member_id: str, *, actor_member_id: str | None = None
    ) -> Member:
        if actor_member_id is not None and self.authz is not None:
            return self.authz.require_member_view_access(member_id, actor_member_id)
        member = self.member_repo.get_by_id(member_id)
        if member is None:
            raise NotFoundError("Member not found.")
        return member

    def create_member(
        self, payload: MemberCreate, *, actor_member_id: str | None = None
    ) -> Member:
        """Create a member, validate unique email, assign workspaces, and log activity."""
        unique_ws_ids = list(dict.fromkeys(payload.workspace_ids))
        if actor_member_id is not None and self.authz is not None:
            self.authz.require_any_admin_workspace(actor_member_id)

        workspaces = (
            self.workspace_repo.list_by_ids(unique_ws_ids, with_members=True)
            if unique_ws_ids
            else []
        )
        if unique_ws_ids and len(workspaces) != len(unique_ws_ids):
            raise NotFoundError("One or more workspaces not found.")

        if actor_member_id is not None and self.authz is not None:
            for ws_id in unique_ws_ids:
                self.authz.require_workspace_access(
                    ws_id, actor_member_id, allowed_roles=WORKSPACE_MANAGE_ROLES
                )

        clean_email = str(payload.email).strip().lower()
        if self.member_repo.get_by_email(clean_email) is not None:
            raise BadRequestError("A team member with this email already exists.")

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

        self.activity_service.record_activity(
            activity_type="member",
            actor_id=actor_member_id or DEFAULT_OWNER_ID,
            message=f"added {member.name} as {member.role}",
            detail=member.email,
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
        if actor_member_id is not None and self.authz is not None:
            member = self.authz.require_member_manage_access(member_id, actor_member_id)
        else:
            member = self.get_member(member_id)

        if payload.email is not None:
            clean_email = str(payload.email).strip().lower()
            if self.member_repo.get_by_email(clean_email, exclude_member_id=member_id) is not None:
                raise BadRequestError("A team member with this email already exists.")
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
        """Remove a non-owner member and reassign their tasks to the workspace owner."""
        if member_id == DEFAULT_OWNER_ID or (
            self.authz is not None and self.workspace_repo.is_owner_of_any_workspace(member_id)
        ):
            raise BadRequestError("Cannot remove the workspace owner.")

        if actor_member_id is not None and self.authz is not None:
            member = self.authz.require_member_manage_access(member_id, actor_member_id)
        else:
            member = self.get_member(member_id)

        if actor_member_id is not None and member_id == actor_member_id:
            raise BadRequestError("Cannot delete your own member profile.")

        owner = self.member_repo.get_by_id(DEFAULT_OWNER_ID)
        fallback_id = owner.id if owner else actor_member_id
        self.task_repo.reassign_assignee(member_id, fallback_id)

        member_name = member.name
        self.member_repo.delete(member)
        self.activity_service.record_activity(
            activity_type="member",
            actor_id=actor_member_id or DEFAULT_OWNER_ID,
            message="removed team member",
            detail=member_name,
        )
        self.member_repo.commit()
