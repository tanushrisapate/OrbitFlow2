from typing import Literal

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models import Member, Project, ProjectMember, Task
from app.repositories import MemberRepository, ProjectRepository, WorkspaceRepository
from app.schemas import (
    ProjectCreate,
    ProjectMemberInviteRequest,
    ProjectMemberResponse,
    ProjectMemberRoleUpdate,
    ProjectUpdate,
)
from app.seed import DEFAULT_OWNER_ID, make_id, offset_iso_date
from app.services.activity_service import ActivityService
from app.services.authorization_service import (
    PROJECT_DELETE_ROLES,
    PROJECT_MANAGE_ROLES,
    WORKSPACE_MANAGE_ROLES,
    AuthorizationService,
)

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
    """Business logic for Project CRUD, per-project RBAC, membership, and cascade cleanup."""

    def __init__(
        self,
        project_repo: ProjectRepository,
        workspace_repo: WorkspaceRepository,
        activity_service: ActivityService,
        authz: AuthorizationService | None = None,
        member_repo: MemberRepository | None = None,
    ) -> None:
        self.project_repo = project_repo
        self.workspace_repo = workspace_repo
        self.activity_service = activity_service
        self.authz = authz
        self.member_repo = member_repo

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
        project_ids: set[str] | None = None
        if actor_member_id is not None and self.authz is not None:
            project_ids = self.authz.get_accessible_project_ids(
                actor_member_id, workspace_id=workspace_id
            )

        projects = self.project_repo.list_all(
            workspace_id=workspace_id,
            project_ids=project_ids,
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

    def _ensure_members_in_workspace(
        self, workspace_id: str, member_ids: list[str]
    ) -> None:
        if self.authz is None:
            return
        for mid in member_ids:
            if self.workspace_repo.get_membership(workspace_id, mid) is None:
                raise BadRequestError(
                    "All project members must belong to the parent workspace."
                )

    def create_project(
        self, payload: ProjectCreate, *, actor_member_id: str | None = None
    ) -> Project:
        """Create a project linked to an existing workspace (Workspace Owner/Admin only)."""
        if actor_member_id is not None and self.authz is not None:
            self.authz.require_workspace_access(
                payload.workspace_id,
                actor_member_id,
                allowed_roles=WORKSPACE_MANAGE_ROLES,
            )
        elif self.workspace_repo.get_by_id(payload.workspace_id) is None:
            raise NotFoundError("Workspace not found.")

        owner_id = actor_member_id or DEFAULT_OWNER_ID
        requested_ids = list(dict.fromkeys(payload.member_ids))
        if owner_id not in requested_ids:
            requested_ids.insert(0, owner_id)

        members = self.activity_service.resolve_members(
            requested_ids, fallback_default=True
        )
        self._ensure_members_in_workspace(payload.workspace_id, [m.id for m in members])

        proj_id = make_id("proj")
        memberships = [
            ProjectMember(
                id=make_id("pm"),
                project_id=proj_id,
                member_id=member.id,
                member=member,
                role="Owner" if member.id == owner_id else "Member",
            )
            for member in members
        ]
        project = Project(
            id=proj_id,
            workspace_id=payload.workspace_id,
            name=payload.name,
            description=payload.description.strip() or "Project plan and milestones.",
            due_date=offset_iso_date(14) if payload.due_date is None else payload.due_date,
            symbol=payload.symbol,
            variant=payload.variant,
            memberships=memberships,
        )
        self.project_repo.add(project)
        self.activity_service.record_activity(
            activity_type="create",
            actor_id=owner_id,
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
        """Update a project and validate project/workspace permissions & membership."""
        if actor_member_id is not None and self.authz is not None:
            project = self.authz.require_project_access(
                project_id,
                actor_member_id,
                allowed_roles=PROJECT_MANAGE_ROLES,
                with_members=True,
            )
        else:
            project = self.project_repo.get_by_id(project_id, with_members=True)
            if project is None:
                raise NotFoundError("Project not found.")

        target_workspace_id = project.workspace_id
        if payload.workspace_id is not None and payload.workspace_id != project.workspace_id:
            if actor_member_id is not None and self.authz is not None:
                self.authz.require_workspace_access(
                    payload.workspace_id,
                    actor_member_id,
                    allowed_roles=WORKSPACE_MANAGE_ROLES,
                )
            elif self.workspace_repo.get_by_id(payload.workspace_id) is None:
                raise NotFoundError("Workspace not found.")
            target_workspace_id = payload.workspace_id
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
            resolved = self.activity_service.resolve_members(payload.member_ids)
            resolved_ids = {m.id for m in resolved}
            self._ensure_members_in_workspace(target_workspace_id, list(resolved_ids))

            existing_by_member = {pm.member_id: pm for pm in project.memberships}
            for pm in existing_by_member.values():
                if pm.role == "Owner" and pm.member_id not in resolved_ids:
                    raise BadRequestError(
                        "Cannot remove a project owner from project members."
                    )

            for pm in list(project.memberships):
                if pm.member_id not in resolved_ids:
                    project.memberships.remove(pm)
            for member in resolved:
                if member.id not in existing_by_member:
                    project.memberships.append(
                        ProjectMember(
                            id=make_id("pm"),
                            project_id=project.id,
                            member_id=member.id,
                            member=member,
                            role="Member",
                        )
                    )
        elif payload.workspace_id is not None:
            self._ensure_members_in_workspace(
                target_workspace_id, [pm.member_id for pm in project.memberships]
            )

        self.project_repo.commit()
        self.project_repo.refresh(project)
        return project

    def delete_project(
        self, project_id: str, *, actor_member_id: str | None = None
    ) -> None:
        """Delete a project (Project Owner only), cascading to tasks and notifications."""
        if actor_member_id is not None and self.authz is not None:
            project = self.authz.require_project_access(
                project_id, actor_member_id, allowed_roles=PROJECT_DELETE_ROLES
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

    def list_project_members(
        self, project_id: str, *, actor_member_id: str | None = None
    ) -> list[ProjectMemberResponse]:
        """List members and their project-specific roles."""
        if actor_member_id is not None and self.authz is not None:
            self.authz.require_project_access(project_id, actor_member_id)
        elif self.project_repo.get_by_id(project_id) is None:
            raise NotFoundError("Project not found.")

        memberships = self.project_repo.list_memberships(project_id)
        return [self._to_member_response(pm) for pm in memberships]

    def invite_project_member(
        self,
        project_id: str,
        payload: ProjectMemberInviteRequest,
        *,
        actor_member_id: str | None = None,
    ) -> ProjectMemberResponse:
        """Add an existing workspace member to a project with Admin, Member, or Viewer role."""
        if actor_member_id is not None and self.authz is not None:
            project = self.authz.require_project_access(
                project_id, actor_member_id, allowed_roles=PROJECT_MANAGE_ROLES
            )
        else:
            project = self.project_repo.get_by_id(project_id)
            if project is None:
                raise NotFoundError("Project not found.")

        member: Member | None = (
            self.member_repo.get_by_id(payload.member_id) if self.member_repo else None
        )
        if member is None:
            raise NotFoundError("Member not found.")

        if self.workspace_repo.get_membership(project.workspace_id, member.id) is None:
            raise BadRequestError(
                "Member must belong to the parent workspace before joining this project."
            )

        if self.project_repo.get_membership(project_id, member.id) is not None:
            raise ConflictError("Member already belongs to this project.")

        pm = ProjectMember(
            id=make_id("pm"),
            project_id=project_id,
            member_id=member.id,
            member=member,
            role=payload.role,
        )
        self.project_repo.add(pm)
        actor_id = actor_member_id or DEFAULT_OWNER_ID
        self.activity_service.record_activity(
            activity_type="member",
            actor_id=actor_id,
            project_id=project.id,
            message=f"added {member.name} to project as {payload.role}",
            detail=project.name,
        )
        if hasattr(self.activity_service, "notify_recipients"):
            actor_name = self.activity_service.get_actor_name(actor_id)
            self.activity_service.notify_recipients(
                recipient_ids=[member.id],
                actor_id=actor_id,
                title=f'{actor_name} added you to "{project.name}" as {payload.role}',
                target_tab="projects",
                project_id=project.id,
            )
        self.project_repo.commit()
        self.project_repo.refresh(pm)
        return self._to_member_response(pm)

    def update_project_member_role(
        self,
        project_id: str,
        target_member_id: str,
        payload: ProjectMemberRoleUpdate,
        *,
        actor_member_id: str | None = None,
    ) -> ProjectMemberResponse:
        """Update a non-owner member's role within this project only."""
        if actor_member_id is not None and self.authz is not None:
            self.authz.require_project_access(
                project_id, actor_member_id, allowed_roles=PROJECT_MANAGE_ROLES
            )
        elif self.project_repo.get_by_id(project_id) is None:
            raise NotFoundError("Project not found.")

        pm = self.project_repo.get_membership(project_id, target_member_id)
        if pm is None:
            raise NotFoundError("Project member not found.")

        if pm.role == "Owner":
            raise BadRequestError("Cannot change a project owner's role.")

        pm.role = payload.role
        self.project_repo.commit()
        self.project_repo.refresh(pm)
        return self._to_member_response(pm)

    def remove_project_member(
        self,
        project_id: str,
        target_member_id: str,
        *,
        actor_member_id: str | None = None,
    ) -> None:
        """Remove a non-owner member from a project (Owner/Admin only)."""
        if actor_member_id is not None and self.authz is not None:
            project = self.authz.require_project_access(
                project_id, actor_member_id, allowed_roles=PROJECT_MANAGE_ROLES
            )
        else:
            project = self.project_repo.get_by_id(project_id)
            if project is None:
                raise NotFoundError("Project not found.")

        pm = self.project_repo.get_membership(project_id, target_member_id)
        if pm is None:
            raise NotFoundError("Project member not found.")

        if pm.role == "Owner":
            raise BadRequestError("Cannot remove a project owner.")

        member_name = pm.member.name if pm.member is not None else target_member_id
        self.project_repo.delete(pm)
        self.activity_service.record_activity(
            activity_type="member",
            actor_id=actor_member_id or DEFAULT_OWNER_ID,
            project_id=project.id,
            message=f"removed {member_name} from project",
            detail=project.name,
        )
        self.project_repo.commit()

    def _to_member_response(self, pm: ProjectMember) -> ProjectMemberResponse:
        member = pm.member
        return ProjectMemberResponse(
            id=pm.id,
            project_id=pm.project_id,
            member_id=pm.member_id,
            role=pm.role,
            name=member.name if member else "",
            initials=member.initials if member else "",
            email=member.email if member else "",
            palette_index=member.palette_index if member else 0,
            joined_at=pm.created_at,
        )
