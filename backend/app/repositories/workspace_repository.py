from datetime import datetime

from sqlalchemy import asc, desc, or_, select, update
from sqlalchemy.orm import selectinload

from app.models import Workspace, WorkspaceInvitation, WorkspaceMember
from app.repositories.base import BaseRepository


class WorkspaceRepository(BaseRepository):
    """Data-access operations for Workspace records."""

    def list_all(
        self,
        *,
        q: str | None = None,
        sort_by: str = "recent",
        sort_order: str = "desc",
        member_id: str | None = None,
    ) -> list[Workspace]:
        stmt = select(Workspace).options(
            selectinload(Workspace.memberships),
            selectinload(Workspace.members),
        )
        if member_id is not None:
            stmt = stmt.where(
                Workspace.memberships.any(WorkspaceMember.member_id == member_id)
            )
        if q and q.strip():
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(Workspace.name.ilike(pattern), Workspace.description.ilike(pattern))
            )

        column = Workspace.name if sort_by == "name" else Workspace.created_at
        order_fn = asc if sort_order == "asc" else desc
        stmt = stmt.order_by(order_fn(column))
        return list(self.db.scalars(stmt))

    def get_by_id(self, workspace_id: str, *, with_members: bool = False) -> Workspace | None:
        if not with_members:
            return self.db.get(Workspace, workspace_id)
        stmt = (
            select(Workspace)
            .options(
                selectinload(Workspace.memberships),
                selectinload(Workspace.members),
            )
            .where(Workspace.id == workspace_id)
        )
        return self.db.scalar(stmt)

    def list_by_ids(self, workspace_ids: list[str], *, with_members: bool = False) -> list[Workspace]:
        if not workspace_ids:
            return []
        stmt = select(Workspace).where(Workspace.id.in_(workspace_ids))
        if with_members:
            stmt = stmt.options(
                selectinload(Workspace.memberships),
                selectinload(Workspace.members),
            )
        return list(self.db.scalars(stmt))

    def get_membership(self, workspace_id: str, member_id: str) -> WorkspaceMember | None:
        return self.db.get(WorkspaceMember, (workspace_id, member_id))

    def list_memberships(self, workspace_id: str) -> list[WorkspaceMember]:
        stmt = (
            select(WorkspaceMember)
            .options(selectinload(WorkspaceMember.member))
            .where(WorkspaceMember.workspace_id == workspace_id)
        )
        return list(self.db.scalars(stmt))

    def list_workspace_ids_for_member(self, member_id: str) -> set[str]:
        stmt = select(WorkspaceMember.workspace_id).where(WorkspaceMember.member_id == member_id)
        return set(self.db.scalars(stmt))

    def list_admin_workspace_ids_for_member(self, member_id: str) -> set[str]:
        role_stmt = select(WorkspaceMember.workspace_id).where(
            WorkspaceMember.member_id == member_id,
            WorkspaceMember.role.in_(("Owner", "Admin")),
        )
        owner_stmt = select(Workspace.id).where(Workspace.owner_id == member_id)
        return set(self.db.scalars(role_stmt)) | set(self.db.scalars(owner_stmt))

    def is_owner_of_any_workspace(self, member_id: str) -> bool:
        stmt = select(Workspace.id).where(Workspace.owner_id == member_id).limit(1)
        return self.db.scalar(stmt) is not None

    def list_member_ids_in_workspaces(self, workspace_ids: set[str]) -> set[str]:
        if not workspace_ids:
            return set()
        stmt = select(WorkspaceMember.member_id).where(
            WorkspaceMember.workspace_id.in_(workspace_ids)
        )
        return set(self.db.scalars(stmt))

    def add_invitation(self, invitation: WorkspaceInvitation) -> WorkspaceInvitation:
        invitation.invited_email = invitation.invited_email.strip().lower()
        self.db.add(invitation)
        return invitation

    def get_invitation_by_token_hash(
        self, token_hash: str, *, for_update: bool = False
    ) -> WorkspaceInvitation | None:
        stmt = select(WorkspaceInvitation).where(
            WorkspaceInvitation.token_hash == token_hash
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def invalidate_pending_invitations(
        self, workspace_id: str, invited_email: str, revoked_at: datetime
    ) -> None:
        clean_email = invited_email.strip().lower()
        stmt = (
            update(WorkspaceInvitation)
            .where(
                WorkspaceInvitation.workspace_id == workspace_id,
                WorkspaceInvitation.invited_email == clean_email,
                WorkspaceInvitation.accepted_at.is_(None),
                WorkspaceInvitation.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
        self.db.execute(stmt)
