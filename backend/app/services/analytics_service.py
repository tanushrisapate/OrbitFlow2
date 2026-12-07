from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from app.core.exceptions import BadRequestError
from app.models import Task
from app.repositories import ProjectRepository, TaskRepository
from app.schemas import (
    AnalyticsSummaryOut,
    CompletionTrendOut,
    MemberWorkloadItem,
    MemberWorkloadOut,
    OverdueAnalysisOut,
    OverdueBucketOut,
    OverdueProjectItem,
    ProjectPerformanceItem,
    ProjectPerformanceOut,
    StatusDistributionItem,
    TaskDistributionOut,
    TrendPoint,
)
from app.schemas.schemas import ISO_DATE_RE
from app.services.authorization_service import AuthorizationService, require_actor_authz
from app.services.dashboard_service import resolve_reference_date
from app.services.task_service import STATUS_LABELS, is_task_overdue

AnalyticsPeriod = Literal["week", "month", "year", "custom"]
ProjectPerfSort = Literal[
    "highest_completion", "lowest_completion", "most_tasks", "most_overdue"
]


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_iso_day(value: str, label: str) -> date:
    if not ISO_DATE_RE.match(value):
        raise BadRequestError(f"{label} must be in YYYY-MM-DD format.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise BadRequestError(f"{label} is not a valid calendar date.") from exc


def _resolve_date_window(
    period: AnalyticsPeriod,
    start_date: str | None,
    end_date: str | None,
    ref_day: date,
) -> tuple[date, date]:
    if period == "custom":
        if not start_date or not end_date:
            raise BadRequestError("startDate and endDate are required for custom date ranges.")
        start = _parse_iso_day(start_date, "startDate")
        end = _parse_iso_day(end_date, "endDate")
        if start > end:
            raise BadRequestError("startDate cannot be after endDate.")
        if (end - start).days > 731:
            raise BadRequestError("Custom date range cannot exceed 731 days.")
        return start, end
    if period == "week":
        return ref_day - timedelta(days=6), ref_day
    if period == "year":
        return date(ref_day.year, 1, 1), date(ref_day.year, 12, 31)
    return ref_day - timedelta(days=29), ref_day


def _valid_completed_utc(task: Task) -> datetime | None:
    """Return actual UTC completion timestamp only when status is done and completed_at exists."""
    if task.status != "done":
        return None
    raw_completed_at = getattr(task, "completed_at", None)
    if raw_completed_at is None:
        return None
    return _ensure_utc(raw_completed_at)


class AnalyticsService:
    """Business logic for project and team analytics, strictly scoped by project membership."""

    def __init__(
        self,
        task_repo: TaskRepository,
        authz: AuthorizationService | None = None,
        project_repo: ProjectRepository | None = None,
    ) -> None:
        self.task_repo = task_repo
        self.authz = authz
        self.project_repo = project_repo

    def _resolve_scoped_tasks(
        self,
        *,
        period: AnalyticsPeriod = "month",
        project_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        reference_date: str | None = None,
        actor_member_id: str | None = None,
    ) -> tuple[str, set[str], list[Task], list[Task], date, date, date]:
        """Authorize actor/project and return (actor_id, target_project_ids, raw_tasks, period_tasks, win_start, win_end, ref_day)."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="access analytics"
        )
        ref_day = resolve_reference_date(reference_date)
        win_start, win_end = _resolve_date_window(period, start_date, end_date, ref_day)

        if project_id is not None and project_id != "all":
            authz.require_project_access(project_id, actor_id)
            target_project_ids = {project_id}
            raw_tasks = self.task_repo.list_for_analytics(project_id=project_id)
        else:
            target_project_ids = authz.get_accessible_project_ids(actor_id)
            raw_tasks = self.task_repo.list_for_analytics(project_ids=target_project_ids)

        start_dt = datetime(win_start.year, win_start.month, win_start.day, 0, 0, 0, tzinfo=timezone.utc)
        end_dt = datetime(win_end.year, win_end.month, win_end.day, 23, 59, 59, 999999, tzinfo=timezone.utc)
        start_iso = win_start.isoformat()
        end_iso = win_end.isoformat()

        period_tasks: list[Task] = []
        for task in raw_tasks:
            created_utc = _ensure_utc(task.created_at)
            completed_utc = _valid_completed_utc(task)
            in_created = start_dt <= created_utc <= end_dt
            in_completed = completed_utc is not None and start_dt <= completed_utc <= end_dt
            in_due = bool(task.due_date) and start_iso <= task.due_date <= end_iso
            if in_created or in_completed or in_due:
                period_tasks.append(task)

        return actor_id, target_project_ids, raw_tasks, period_tasks, win_start, win_end, ref_day

    @staticmethod
    def _build_completion_buckets(
        tasks: list[Task],
        *,
        period: AnalyticsPeriod,
        win_start: date,
        win_end: date,
    ) -> tuple[Literal["daily", "weekly", "monthly"], list[TrendPoint], int]:
        """Group strictly completed_at timestamps into daily/weekly/monthly buckets without created_at fallback."""
        start_dt = datetime(win_start.year, win_start.month, win_start.day, 0, 0, 0, tzinfo=timezone.utc)
        end_dt = datetime(win_end.year, win_end.month, win_end.day, 23, 59, 59, 999999, tzinfo=timezone.utc)

        completion_dates: list[date] = []
        missing_completed_at = 0
        for t in tasks:
            if t.status != "done":
                continue
            comp_dt = _valid_completed_utc(t)
            if comp_dt is None:
                missing_completed_at += 1
                continue
            if start_dt <= comp_dt <= end_dt:
                completion_dates.append(comp_dt.date())

        span_days = (win_end - win_start).days + 1
        if period == "year" or span_days > 120:
            counts_by_month: dict[tuple[int, int], int] = defaultdict(int)
            for d in completion_dates:
                counts_by_month[(d.year, d.month)] += 1
            points: list[TrendPoint] = []
            cur_y, cur_m = win_start.year, win_start.month
            while (cur_y, cur_m) <= (win_end.year, win_end.month):
                label = date(cur_y, cur_m, 1).strftime("%b %y" if span_days > 366 else "%b")
                points.append(TrendPoint(label=label, value=counts_by_month[(cur_y, cur_m)]))
                if cur_m == 12:
                    cur_y += 1
                    cur_m = 1
                else:
                    cur_m += 1
            return "monthly", points, missing_completed_at

        if span_days <= 31:
            counts_by_day: dict[date, int] = defaultdict(int)
            for d in completion_dates:
                counts_by_day[d] += 1
            points = []
            for offset in range(span_days):
                day_val = win_start + timedelta(days=offset)
                points.append(TrendPoint(label=day_val.strftime("%b %d"), value=counts_by_day[day_val]))
            return "daily", points, missing_completed_at

        points = []
        cursor = win_start
        while cursor <= win_end:
            bucket_end = min(cursor + timedelta(days=6), win_end)
            val = sum(1 for d in completion_dates if cursor <= d <= bucket_end)
            points.append(TrendPoint(label=cursor.strftime("%b %d"), value=val))
            cursor += timedelta(days=7)
        return "weekly", points, missing_completed_at

    @staticmethod
    def _build_quarterly_summary_trend(
        tasks: list[Task],
        period: AnalyticsPeriod,
        win_start: date,
        win_end: date,
    ) -> list[TrendPoint]:
        """Compute 4-bucket summary trend strictly from valid completed_at timestamps."""
        start_dt = datetime(win_start.year, win_start.month, win_start.day, 0, 0, 0, tzinfo=timezone.utc)
        end_dt = datetime(win_end.year, win_end.month, win_end.day, 23, 59, 59, 999999, tzinfo=timezone.utc)
        labels = (
            ["Q1", "Q2", "Q3", "Q4"]
            if period == "year"
            else ["Day 1", "Day 2", "Day 3", "Day 4"]
            if period == "week"
            else ["Week 1", "Week 2", "Week 3", "Week 4"]
        )
        span_days = max(1, (win_end - win_start).days + 1)
        counts = [0, 0, 0, 0]
        for t in tasks:
            comp_dt = _valid_completed_utc(t)
            if comp_dt is None or not (start_dt <= comp_dt <= end_dt):
                continue
            if period == "year":
                idx = (comp_dt.month - 1) // 3
            else:
                elapsed = (comp_dt.date() - win_start).days
                idx = min(3, max(0, (elapsed * 4) // span_days))
            counts[idx] += 1
        return [TrendPoint(label=lbl, value=counts[idx]) for idx, lbl in enumerate(labels)]

    def get_analytics_summary(
        self,
        *,
        period: AnalyticsPeriod = "month",
        project_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        reference_date: str | None = None,
        actor_member_id: str | None = None,
    ) -> AnalyticsSummaryOut:
        """Compute period KPIs (using real completed_at timestamps) and current overdue rate."""
        _, _, raw_tasks, period_tasks, win_start, win_end, ref_day = self._resolve_scoped_tasks(
            period=period,
            project_id=project_id,
            start_date=start_date,
            end_date=end_date,
            reference_date=reference_date,
            actor_member_id=actor_member_id,
        )
        today_str = ref_day.isoformat()
        start_dt = datetime(win_start.year, win_start.month, win_start.day, 0, 0, 0, tzinfo=timezone.utc)
        end_dt = datetime(win_end.year, win_end.month, win_end.day, 23, 59, 59, 999999, tzinfo=timezone.utc)

        # Period-scoped workflow totals
        total = len(period_tasks)
        completed = sum(1 for t in period_tasks if t.status == "done")
        in_progress = sum(1 for t in period_tasks if t.status == "in_progress")
        review = sum(1 for t in period_tasks if t.status == "review")
        todo = sum(1 for t in period_tasks if t.status == "todo")
        pending = total - completed
        completion_rate = round((completed / total) * 100) if total > 0 else 0

        # Current-state overdue backlog across authorized project(s)
        overdue = sum(1 for t in raw_tasks if is_task_overdue(t, today_str))
        tasks_with_due_date = sum(1 for t in raw_tasks if bool(t.due_date))
        overdue_rate = (
            round((overdue / tasks_with_due_date) * 100) if tasks_with_due_date > 0 else 0
        )

        # Strict completed_at activity metrics (no created_at fallback)
        missing_completed_at = 0
        completed_in_period: list[Task] = []
        duration_hours: list[float] = []
        for t in raw_tasks:
            if t.status != "done":
                continue
            comp_dt = _valid_completed_utc(t)
            if comp_dt is None:
                missing_completed_at += 1
                continue
            if start_dt <= comp_dt <= end_dt:
                completed_in_period.append(t)
                delta_sec = (comp_dt - _ensure_utc(t.created_at)).total_seconds()
                if delta_sec >= 0:
                    duration_hours.append(delta_sec / 3600.0)

        avg_completion_hours = (
            round(sum(duration_hours) / len(duration_hours), 1)
            if duration_hours
            else None
        )

        summary_trend = self._build_quarterly_summary_trend(
            raw_tasks, period, win_start, win_end
        )

        return AnalyticsSummaryOut(
            total=total,
            completed=completed,
            in_progress=in_progress,
            review=review,
            todo=todo,
            pending=pending,
            overdue=overdue,
            completion_rate=completion_rate,
            tasks_completed=len(completed_in_period),
            missing_completed_at_count=missing_completed_at,
            avg_completion_hours=avg_completion_hours,
            avg_completion_sample_size=len(duration_hours),
            tasks_with_due_date=tasks_with_due_date,
            overdue_rate=overdue_rate,
            period=period,
            start_date=win_start.isoformat(),
            end_date=win_end.isoformat(),
            overdue_scope_mode="current_state",
            trend=summary_trend,
        )

    def get_completion_trend(
        self,
        *,
        period: AnalyticsPeriod = "month",
        project_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        reference_date: str | None = None,
        actor_member_id: str | None = None,
    ) -> CompletionTrendOut:
        """Return historical completion series strictly from non-null completed_at timestamps."""
        _, _, raw_tasks, _, win_start, win_end, _ = self._resolve_scoped_tasks(
            period=period,
            project_id=project_id,
            start_date=start_date,
            end_date=end_date,
            reference_date=reference_date,
            actor_member_id=actor_member_id,
        )
        grouping, points, missing_completed_at = self._build_completion_buckets(
            raw_tasks, period=period, win_start=win_start, win_end=win_end
        )
        return CompletionTrendOut(
            grouping=grouping,
            start_date=win_start.isoformat(),
            end_date=win_end.isoformat(),
            total_completed=sum(p.value for p in points),
            missing_completed_at_count=missing_completed_at,
            scope_mode="activity_in_period",
            points=points,
        )

    def get_task_distribution(
        self,
        *,
        period: AnalyticsPeriod = "month",
        project_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        reference_date: str | None = None,
        actor_member_id: str | None = None,
    ) -> TaskDistributionOut:
        """Return workflow status distribution for tasks active or due in the selected period."""
        _, _, _, period_tasks, _, _, _ = self._resolve_scoped_tasks(
            period=period,
            project_id=project_id,
            start_date=start_date,
            end_date=end_date,
            reference_date=reference_date,
            actor_member_id=actor_member_id,
        )
        total = len(period_tasks)
        counts: dict[str, int] = defaultdict(int)
        for t in period_tasks:
            counts[t.status] += 1

        statuses = [
            StatusDistributionItem(
                status=status_key,
                label=label,
                count=counts[status_key],
                percentage=round((counts[status_key] / total) * 100) if total > 0 else 0,
            )
            for status_key, label in STATUS_LABELS.items()
        ]
        return TaskDistributionOut(total=total, scope_mode="period_scope", statuses=statuses)

    def get_project_performance(
        self,
        *,
        period: AnalyticsPeriod = "month",
        project_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        reference_date: str | None = None,
        sort_by: ProjectPerfSort = "highest_completion",
        actor_member_id: str | None = None,
    ) -> ProjectPerformanceOut:
        """Compare performance metrics across all accessible projects matching the period filter."""
        _, target_project_ids, _, period_tasks, _, _, ref_day = self._resolve_scoped_tasks(
            period=period,
            project_id=project_id,
            start_date=start_date,
            end_date=end_date,
            reference_date=reference_date,
            actor_member_id=actor_member_id,
        )
        if not target_project_ids or self.project_repo is None:
            return ProjectPerformanceOut(sort_by=sort_by, scope_mode="period_scope", items=[])

        today_str = ref_day.isoformat()
        projects = self.project_repo.list_with_workspace(target_project_ids)
        tasks_by_proj: dict[str, list[Task]] = defaultdict(list)
        for t in period_tasks:
            tasks_by_proj[t.project_id].append(t)

        items: list[ProjectPerformanceItem] = []
        for proj in projects:
            proj_tasks = tasks_by_proj[proj.id]
            total = len(proj_tasks)
            completed = sum(1 for t in proj_tasks if t.status == "done")
            pending = total - completed
            overdue = sum(1 for t in proj_tasks if is_task_overdue(t, today_str))
            pct = round((completed / total) * 100) if total > 0 else 0
            items.append(
                ProjectPerformanceItem(
                    project_id=proj.id,
                    project_name=proj.name,
                    workspace_name=proj.workspace.name if proj.workspace is not None else "",
                    total_tasks=total,
                    completed_tasks=completed,
                    pending_tasks=pending,
                    overdue_tasks=overdue,
                    completion_percentage=pct,
                )
            )

        if sort_by == "lowest_completion":
            items.sort(key=lambda r: (r.completion_percentage, -r.total_tasks, r.project_name.lower()))
        elif sort_by == "most_tasks":
            items.sort(key=lambda r: (-r.total_tasks, -r.completion_percentage, r.project_name.lower()))
        elif sort_by == "most_overdue":
            items.sort(key=lambda r: (-r.overdue_tasks, -r.total_tasks, r.project_name.lower()))
        else:
            items.sort(key=lambda r: (-r.completion_percentage, -r.total_tasks, r.project_name.lower()))

        return ProjectPerformanceOut(sort_by=sort_by, scope_mode="period_scope", items=items)

    def get_member_workload(
        self,
        *,
        period: AnalyticsPeriod = "month",
        project_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        reference_date: str | None = None,
        actor_member_id: str | None = None,
    ) -> MemberWorkloadOut:
        """Aggregate workload strictly for actual ProjectMember identities in authorized projects."""
        _, target_project_ids, _, period_tasks, _, _, ref_day = self._resolve_scoped_tasks(
            period=period,
            project_id=project_id,
            start_date=start_date,
            end_date=end_date,
            reference_date=reference_date,
            actor_member_id=actor_member_id,
        )
        if not target_project_ids or self.project_repo is None:
            return MemberWorkloadOut(scope_mode="period_scope", items=[])

        today_str = ref_day.isoformat()
        memberships = self.project_repo.list_memberships_for_projects(target_project_ids)
        members_by_id = {}
        for pm in memberships:
            if pm.member is not None and pm.member_id not in members_by_id:
                members_by_id[pm.member_id] = pm.member

        tasks_by_member: dict[str, list[Task]] = defaultdict(list)
        for t in period_tasks:
            if t.assignee_id and t.assignee_id in members_by_id:
                tasks_by_member[t.assignee_id].append(t)

        items: list[MemberWorkloadItem] = []
        for member_id, member in members_by_id.items():
            assigned = tasks_by_member[member_id]
            total = len(assigned)
            completed = sum(1 for t in assigned if t.status == "done")
            pending = total - completed
            overdue = sum(1 for t in assigned if is_task_overdue(t, today_str))
            pct = round((completed / total) * 100) if total > 0 else 0
            items.append(
                MemberWorkloadItem(
                    member_id=member_id,
                    name=member.name,
                    initials=member.initials,
                    palette_index=member.palette_index,
                    assigned_tasks=total,
                    completed_tasks=completed,
                    pending_tasks=pending,
                    overdue_tasks=overdue,
                    completion_percentage=pct,
                )
            )

        items.sort(key=lambda r: (-r.assigned_tasks, -r.completed_tasks, r.name.lower()))
        return MemberWorkloadOut(scope_mode="period_scope", items=items)

    def get_overdue_analysis(
        self,
        *,
        period: AnalyticsPeriod = "month",
        project_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        reference_date: str | None = None,
        actor_member_id: str | None = None,
    ) -> OverdueAnalysisOut:
        """Group current overdue incomplete tasks across authorized projects by duration and project."""
        _, target_project_ids, raw_tasks, _, _, _, ref_day = self._resolve_scoped_tasks(
            period=period,
            project_id=project_id,
            start_date=start_date,
            end_date=end_date,
            reference_date=reference_date,
            actor_member_id=actor_member_id,
        )
        today_str = ref_day.isoformat()
        overdue_tasks = [t for t in raw_tasks if is_task_overdue(t, today_str)]

        proj_names: dict[str, str] = {}
        if self.project_repo is not None and target_project_ids:
            for proj in self.project_repo.list_with_workspace(target_project_ids):
                proj_names[proj.id] = proj.name

        b_1_3 = 0
        b_4_7 = 0
        b_over_7 = 0
        per_project: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])

        for t in overdue_tasks:
            try:
                days_late = (ref_day - date.fromisoformat(t.due_date)).days
            except ValueError:
                continue
            if days_late <= 3:
                b_1_3 += 1
                per_project[t.project_id][0] += 1
            elif days_late <= 7:
                b_4_7 += 1
                per_project[t.project_id][1] += 1
            else:
                b_over_7 += 1
                per_project[t.project_id][2] += 1

        by_project = [
            OverdueProjectItem(
                project_id=pid,
                project_name=proj_names.get(pid, pid),
                days_1_to_3=counts[0],
                days_4_to_7=counts[1],
                days_over_7=counts[2],
                total_overdue=counts[0] + counts[1] + counts[2],
            )
            for pid, counts in per_project.items()
        ]
        by_project.sort(key=lambda r: (-r.total_overdue, r.project_name.lower()))

        return OverdueAnalysisOut(
            total_overdue=b_1_3 + b_4_7 + b_over_7,
            scope_mode="current_state",
            by_duration=[
                OverdueBucketOut(bucket="1_3_days", label="1–3 days", count=b_1_3),
                OverdueBucketOut(bucket="4_7_days", label="4–7 days", count=b_4_7),
                OverdueBucketOut(bucket="over_7_days", label="More than 7 days", count=b_over_7),
            ],
            by_project=by_project,
        )
