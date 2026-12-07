from typing import Literal

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models import Member, Project, ProjectMember, Task
from app.repositories import MemberRepository, ProjectRepository, TaskRepository, WorkspaceRepository
from app.schemas import (
    ProjectCreate,
    ProjectMemberInviteRequest,
    ProjectMemberResponse,
    ProjectMemberRoleUpdate,
    ProjectUpdate,
)
from app.seed import make_id, offset_iso_date
from app.services.activity_service import ActivityService
from app.services.authorization_service import (
    PROJECT_DELETE_ROLES,
    PROJECT_MANAGE_ROLES,
    WORKSPACE_MANAGE_ROLES,
    AuthorizationService,
    require_actor_authz,
    select_project_replacement_assignee,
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
        task_repo: TaskRepository | None = None,
    ) -> None:
        self.project_repo = project_repo
        self.workspace_repo = workspace_repo
        self.activity_service = activity_service
        self.authz = authz
        self.member_repo = member_repo
        self.task_repo = task_repo

    def _reassign_project_tasks(
        self, project: Project, removed_member_id: str, actor_member_id: str | None
    ) -> None:
        if self.task_repo is None:
            return
        ws = getattr(project, "workspace", None) or self.workspace_repo.get_by_id(project.workspace_id)
        fallback_id = select_project_replacement_assignee(
            list(project.memberships),
            removed_member_id,
            workspace_owner_id=ws.owner_id if ws is not None else None,
        )
        self.task_repo.reassign_assignee(
            removed_member_id, fallback_id, project_ids={project.id}
        )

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
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="list projects"
        )
        project_ids = authz.get_accessible_project_ids(
            actor_id, workspace_id=workspace_id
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
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="view this project"
        )
        return authz.require_project_access(
            project_id, actor_id, with_members=True
        )

    def _ensure_members_in_workspace(
        self, workspace_id: str, member_ids: list[str]
    ) -> None:
        if self.authz is None:
            raise BadRequestError("Authorization context is required.")
        for mid in member_ids:
            if self.workspace_repo.get_membership(workspace_id, mid) is None:
                raise BadRequestError(
                    "All project members must belong to the parent workspace."
                )

    def create_project(
        self, payload: ProjectCreate, *, actor_member_id: str | None = None
    ) -> Project:
        """Create a project inside a workspace the actor belongs to; creator becomes Project Admin."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="create a project"
        )
        authz.require_workspace_access(
            payload.workspace_id,
            actor_id,
        )

        owner_id = actor_id
        requested_ids = list(dict.fromkeys(payload.member_ids))
        if owner_id not in requested_ids:
            requested_ids.insert(0, owner_id)

        members = self.activity_service.resolve_members(requested_ids)
        self._ensure_members_in_workspace(payload.workspace_id, [m.id for m in members])

        proj_id = make_id("proj")
        memberships = [
            ProjectMember(
                id=make_id("pm"),
                project_id=proj_id,
                member_id=member.id,
                member=member,
                role="Admin" if member.id == owner_id else "Member",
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
        if hasattr(self.project_repo, "db"):
            self.project_repo.db.flush()
        self.activity_service.record_activity(
            activity_type="create",
            actor_id=owner_id,
            workspace_id=project.workspace_id,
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
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="update this project"
        )
        project = authz.require_project_access(
            project_id,
            actor_id,
            allowed_roles=PROJECT_MANAGE_ROLES,
            with_members=True,
        )

        target_workspace_id = project.workspace_id
        if payload.workspace_id is not None and payload.workspace_id != project.workspace_id:
            authz.require_workspace_access(
                payload.workspace_id,
                actor_id,
                allowed_roles=WORKSPACE_MANAGE_ROLES,
            )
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
            remaining_admins = [
                pm
                for pm in project.memberships
                if pm.member_id in resolved_ids and pm.role in ("Admin", "Owner")
            ]
            if not remaining_admins:
                raise BadRequestError("Project must retain at least one Admin.")

            for pm in list(project.memberships):
                if pm.member_id not in resolved_ids:
                    self._reassign_project_tasks(project, pm.member_id, actor_member_id)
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
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="delete this project"
        )
        project = authz.require_project_access(
            project_id, actor_id, allowed_roles=PROJECT_DELETE_ROLES
        )

        self.activity_service.delete_project_notifications({project_id})
        if hasattr(self.activity_service, "delete_project_activities"):
            self.activity_service.delete_project_activities({project_id})
        proj_name = project.name
        self.project_repo.delete(project)
        if hasattr(self.project_repo, "db"):
            self.project_repo.db.flush()
        self.activity_service.record_activity(
            activity_type="update",
            actor_id=actor_id,
            workspace_id=None,
            project_id=None,
            message="deleted project",
            detail=proj_name,
        )
        self.project_repo.commit()

    def list_project_members(
        self, project_id: str, *, actor_member_id: str | None = None
    ) -> list[ProjectMemberResponse]:
        """List members and their project-specific roles."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="list project members"
        )
        authz.require_project_access(project_id, actor_id)

        memberships = self.project_repo.list_memberships(project_id)
        return [self._to_member_response(pm) for pm in memberships]

    def invite_project_member(
        self,
        project_id: str,
        payload: ProjectMemberInviteRequest,
        *,
        actor_member_id: str | None = None,
    ) -> ProjectMemberResponse:
        """Add an existing workspace member to a project with Admin or Member role."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="add project members"
        )
        project = authz.require_project_access(
            project_id, actor_id, allowed_roles=PROJECT_MANAGE_ROLES
        )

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
        self.activity_service.record_activity(
            activity_type="member",
            actor_id=actor_id,
            workspace_id=project.workspace_id,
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

    @staticmethod
    def _admin_count(memberships: list[ProjectMember]) -> int:
        return sum(1 for pm in memberships if pm.role in ("Admin", "Owner"))

    def update_project_member_role(
        self,
        project_id: str,
        target_member_id: str,
        payload: ProjectMemberRoleUpdate,
        *,
        actor_member_id: str | None = None,
    ) -> ProjectMemberResponse:
        """Update a member's role within this project while ensuring an Admin remains."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="update project member roles"
        )
        project = authz.require_project_access(
            project_id,
            actor_id,
            allowed_roles=PROJECT_MANAGE_ROLES,
            with_members=True,
        )

        pm = self.project_repo.get_membership(project_id, target_member_id)
        if pm is None:
            raise NotFoundError("Project member not found.")

        if pm.role in ("Admin", "Owner") and payload.role != "Admin":
            if self._admin_count(list(project.memberships)) <= 1:
                raise BadRequestError("Project must retain at least one Admin.")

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
        """Remove a project member (Project Admin only) while ensuring an Admin remains."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="remove project members"
        )
        project = authz.require_project_access(
            project_id,
            actor_id,
            allowed_roles=PROJECT_MANAGE_ROLES,
            with_members=True,
        )

        pm = self.project_repo.get_membership(project_id, target_member_id)
        if pm is None:
            raise NotFoundError("Project member not found.")

        if pm.role in ("Admin", "Owner") and self._admin_count(list(project.memberships)) <= 1:
            raise BadRequestError("Project must retain at least one Admin.")

        member_name = pm.member.name if pm.member is not None else target_member_id
        self._reassign_project_tasks(project, target_member_id, actor_id)
        self.project_repo.delete(pm)
        self.activity_service.record_activity(
            activity_type="member",
            actor_id=actor_id,
            workspace_id=project.workspace_id,
            project_id=project.id,
            message=f"removed {member_name} from project",
            detail=project.name,
        )
        self.project_repo.commit()

    def _to_member_response(self, pm: ProjectMember) -> ProjectMemberResponse:
        member = pm.member
        role = "Admin" if pm.role == "Owner" else pm.role
        return ProjectMemberResponse(
            id=pm.id,
            project_id=pm.project_id,
            member_id=pm.member_id,
            role=role,
            name=member.name if member else "",
            initials=member.initials if member else "",
            email=member.email if member else "",
            palette_index=member.palette_index if member else 0,
            joined_at=pm.created_at,
        )
