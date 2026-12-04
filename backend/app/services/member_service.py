from app.core.exceptions import BadRequestError, NotFoundError
from app.models import Member
from app.repositories import MemberRepository, TaskRepository, WorkspaceRepository
from app.schemas import MemberCreate, MemberRole, MemberUpdate
from app.seed import DEFAULT_OWNER_ID, get_initials, make_id
from app.services.activity_service import ActivityService


class MemberService:
    """Business logic for team member CRUD, email uniqueness, and task reassignment."""

    def __init__(
        self,
        member_repo: MemberRepository,
        workspace_repo: WorkspaceRepository,
        task_repo: TaskRepository,
        activity_service: ActivityService,
    ) -> None:
        self.member_repo = member_repo
        self.workspace_repo = workspace_repo
        self.task_repo = task_repo
        self.activity_service = activity_service

    def list_members(
        self,
        *,
        role: MemberRole | None = None,
        q: str | None = None,
    ) -> list[Member]:
        """List team members with optional role and search filters."""
        return self.member_repo.list_all(role=role, q=q)

    def get_member(self, member_id: str) -> Member:
        member = self.member_repo.get_by_id(member_id)
        if member is None:
            raise NotFoundError("Member not found.")
        return member

    def create_member(self, payload: MemberCreate) -> Member:
        """Create a member, validate unique email, assign workspaces, and log activity."""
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

        if payload.workspace_ids:
            unique_ws_ids = list(dict.fromkeys(payload.workspace_ids))
            workspaces = self.workspace_repo.list_by_ids(unique_ws_ids, with_members=True)
            if len(workspaces) != len(unique_ws_ids):
                raise NotFoundError("One or more workspaces not found.")
            for ws in workspaces:
                if member not in ws.members:
                    ws.members.append(member)

        self.activity_service.record_activity(
            activity_type="member",
            message=f"added {member.name} as {member.role}",
            detail=member.email,
        )
        self.member_repo.commit()
        self.member_repo.refresh(member)
        return member

    def update_member(self, member_id: str, payload: MemberUpdate) -> Member:
        """Update member profile/role and keep initials and email uniqueness valid."""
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

    def delete_member(self, member_id: str) -> None:
        """Remove a non-owner member and reassign their tasks to the workspace owner."""
        if member_id == DEFAULT_OWNER_ID:
            raise BadRequestError("Cannot remove the workspace owner.")

        member = self.get_member(member_id)
        owner = self.member_repo.get_by_id(DEFAULT_OWNER_ID)
        fallback_id = owner.id if owner else None
        self.task_repo.reassign_assignee(member_id, fallback_id)

        member_name = member.name
        self.member_repo.delete(member)
        self.activity_service.record_activity(
            activity_type="member",
            message="removed team member",
            detail=member_name,
        )
        self.member_repo.commit()
