from datetime import date, timedelta

from app.core.exceptions import BadRequestError
from app.models import Task
from app.repositories import MemberRepository, ProjectRepository, TaskRepository
from app.schemas import (
    DashboardActivityOut,
    DashboardProjectOut,
    DashboardSummaryOut,
    DashboardTaskFilter,
    DashboardTaskOut,
)
from app.schemas.schemas import ISO_DATE_RE
from app.services.activity_service import ActivityService
from app.services.authorization_service import AuthorizationService, require_actor_authz
from app.services.task_service import PRIORITY_WEIGHT, is_task_overdue


def resolve_reference_date(reference_date: str | None = None) -> date:
    """Validate and parse an optional YYYY-MM-DD reference date, defaulting to today."""
    if reference_date is None or reference_date == "":
        return date.today()
    if not ISO_DATE_RE.match(reference_date):
        raise BadRequestError("referenceDate must be in YYYY-MM-DD format.")
    try:
        return date.fromisoformat(reference_date)
    except ValueError as exc:
        raise BadRequestError("referenceDate is not a valid calendar date.") from exc


def classify_task_due_bucket(task: Task, ref_day: date) -> str | None:
    """Classify an incomplete task into non-overlapping due buckets: overdue, today, upcoming."""
    if task.status == "done" or not task.due_date:
        return None
    today_iso = ref_day.isoformat()
    if task.due_date < today_iso:
        return "overdue"
    if task.due_date == today_iso:
        return "today"
    upcoming_end_iso = (ref_day + timedelta(days=7)).isoformat()
    if today_iso < task.due_date <= upcoming_end_iso:
        return "upcoming"
    return None


class DashboardService:
    """Business logic for personal daily productivity Dashboard endpoints."""

    def __init__(
        self,
        task_repo: TaskRepository,
        project_repo: ProjectRepository,
        member_repo: MemberRepository,
        activity_service: ActivityService,
        authz: AuthorizationService | None = None,
    ) -> None:
        self.task_repo = task_repo
        self.project_repo = project_repo
        self.member_repo = member_repo
        self.activity_service = activity_service
        self.authz = authz

    def _resolve_scope(
        self, actor_member_id: str | None, workspace_id: str | None
    ) -> tuple[str, AuthorizationService, str | None, set[str]]:
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="access dashboard"
        )
        ws_filter = workspace_id if workspace_id and workspace_id != "all" else None
        if ws_filter is not None:
            authz.require_workspace_access(ws_filter, actor_id)
            project_ids = authz.get_accessible_project_ids(actor_id, workspace_id=ws_filter)
        else:
            project_ids = authz.get_accessible_project_ids(actor_id)
        return actor_id, authz, ws_filter, project_ids

    def get_summary(
        self,
        *,
        workspace_id: str | None = None,
        reference_date: str | None = None,
        actor_member_id: str | None = None,
    ) -> DashboardSummaryOut:
        """Compute personal task counts (due today, overdue, upcoming) in accessible scope."""
        actor_id, authz, ws_filter, project_ids = self._resolve_scope(
            actor_member_id, workspace_id
        )
        ref_day = resolve_reference_date(reference_date)
        assigned_tasks = self.task_repo.list_assigned_tasks_with_context(
            assignee_id=actor_id,
            project_ids=project_ids,
        )

        due_today = 0
        overdue = 0
        upcoming = 0
        for task in assigned_tasks:
            bucket = classify_task_due_bucket(task, ref_day)
            if bucket == "today":
                due_today += 1
            elif bucket == "overdue":
                overdue += 1
            elif bucket == "upcoming":
                upcoming += 1

        ws_count = 1 if ws_filter is not None else len(authz.get_accessible_workspace_ids(actor_id))
        return DashboardSummaryOut(
            my_tasks=len(assigned_tasks),
            due_today=due_today,
            overdue=overdue,
            upcoming=upcoming,
            accessible_projects_count=len(project_ids),
            accessible_workspaces_count=ws_count,
            reference_date=ref_day.isoformat(),
        )

    def list_my_tasks(
        self,
        *,
        workspace_id: str | None = None,
        task_filter: DashboardTaskFilter = "all",
        reference_date: str | None = None,
        actor_member_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[DashboardTaskOut], int]:
        """Return paginated personal tasks ordered by urgency with project & workspace labels."""
        actor_id, _, _, project_ids = self._resolve_scope(actor_member_id, workspace_id)
        ref_day = resolve_reference_date(reference_date)
        today_iso = ref_day.isoformat()
        assigned_tasks = self.task_repo.list_assigned_tasks_with_context(
            assignee_id=actor_id,
            project_ids=project_ids,
        )

        if task_filter != "all":
            filtered = [
                t for t in assigned_tasks if classify_task_due_bucket(t, ref_day) == task_filter
            ]
        else:
            filtered = list(assigned_tasks)

        def _sort_key(t: Task) -> tuple:
            bucket = classify_task_due_bucket(t, ref_day)
            is_done = 1 if t.status == "done" else 0
            bucket_rank = {"overdue": 0, "today": 1, "upcoming": 2}.get(bucket, 3)
            prio = -PRIORITY_WEIGHT.get(t.priority, 1)
            due_sort = (t.due_date == "", t.due_date)
            return (is_done, bucket_rank, due_sort, prio, -t.created_at.timestamp())

        filtered.sort(key=_sort_key)
        total = len(filtered)
        page = filtered[offset : offset + limit]

        items = [
            DashboardTaskOut(
                id=t.id,
                title=t.title,
                status=t.status,
                priority=t.priority,
                due_date=t.due_date,
                project_id=t.project_id,
                project_name=t.project.name if t.project is not None else "",
                workspace_id=t.project.workspace_id if t.project is not None else "",
                workspace_name=(
                    t.project.workspace.name
                    if t.project is not None and t.project.workspace is not None
                    else ""
                ),
                is_overdue=is_task_overdue(t, today_iso),
                created_at=t.created_at,
                completed_at=t.completed_at,
            )
            for t in page
        ]
        return items, total

    def list_my_projects(
        self,
        *,
        workspace_id: str | None = None,
        reference_date: str | None = None,
        actor_member_id: str | None = None,
    ) -> list[DashboardProjectOut]:
        """Return project summaries strictly for projects where the actor holds membership."""
        actor_id, _, _, project_ids = self._resolve_scope(actor_member_id, workspace_id)
        ref_day = resolve_reference_date(reference_date)
        today_iso = ref_day.isoformat()
        projects = self.project_repo.list_with_workspace_and_tasks(project_ids)
        projects.sort(key=lambda p: p.created_at, reverse=True)

        result: list[DashboardProjectOut] = []
        for proj in projects:
            total_tasks = len(proj.tasks)
            completed_tasks = sum(1 for t in proj.tasks if t.status == "done")
            my_tasks_count = sum(1 for t in proj.tasks if t.assignee_id == actor_id)
            completion_pct = round((completed_tasks / total_tasks) * 100) if total_tasks > 0 else 0

            task_deadlines = [
                t.due_date
                for t in proj.tasks
                if t.status != "done" and t.due_date and t.due_date >= today_iso
            ]
            if task_deadlines:
                next_deadline: str | None = min(task_deadlines)
            elif proj.due_date and proj.due_date >= today_iso:
                next_deadline = proj.due_date
            else:
                next_deadline = None

            result.append(
                DashboardProjectOut(
                    id=proj.id,
                    name=proj.name,
                    description=proj.description,
                    symbol=proj.symbol,
                    variant=proj.variant,
                    workspace_id=proj.workspace_id,
                    workspace_name=proj.workspace.name if proj.workspace is not None else "",
                    total_tasks=total_tasks,
                    completed_tasks=completed_tasks,
                    my_tasks_count=my_tasks_count,
                    completion_percentage=completion_pct,
                    next_deadline=next_deadline,
                )
            )
        return result

    def list_recent_activity(
        self,
        *,
        workspace_id: str | None = None,
        actor_member_id: str | None = None,
        limit: int = 8,
    ) -> list[DashboardActivityOut]:
        """Return recent authorized activities with resolved actor and project names."""
        actor_id, _, ws_filter, _ = self._resolve_scope(actor_member_id, workspace_id)
        activities, _ = self.activity_service.list_activities_paginated(
            workspace_id=ws_filter,
            actor_member_id=actor_id,
            limit=limit,
            offset=0,
        )
        if not activities:
            return []

        actor_ids = sorted({a.actor_id for a in activities if a.actor_id})
        project_ids = {a.project_id for a in activities if a.project_id}
        members = {m.id: m for m in self.member_repo.list_by_ids(actor_ids)} if actor_ids else {}
        projects = (
            {p.id: p for p in self.project_repo.list_with_workspace(project_ids)}
            if project_ids
            else {}
        )

        items: list[DashboardActivityOut] = []
        for act in activities:
            actor = members.get(act.actor_id) if act.actor_id else None
            project = projects.get(act.project_id) if act.project_id else None
            items.append(
                DashboardActivityOut(
                    id=act.id,
                    type=act.type,
                    actor_id=act.actor_id,
                    actor_name=actor.name if actor is not None else "Team Member",
                    actor_initials=actor.initials if actor is not None else "TM",
                    workspace_id=act.workspace_id,
                    project_id=act.project_id,
                    project_name=project.name if project is not None else None,
                    task_id=act.task_id,
                    message=act.message,
                    detail=act.detail,
                    created_at=act.created_at,
                )
            )
        return items
