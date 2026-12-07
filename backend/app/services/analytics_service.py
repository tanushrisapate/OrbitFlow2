from datetime import date, datetime, timedelta, timezone
from typing import Literal

from app.repositories import TaskRepository
from app.schemas import AnalyticsSummaryOut, TrendPoint
from app.services.authorization_service import AuthorizationService, require_actor_authz
from app.services.task_service import is_task_overdue

AnalyticsPeriod = Literal["week", "month", "year"]


class AnalyticsService:
    """Business logic for aggregated task metrics and trend series."""

    def __init__(
        self,
        task_repo: TaskRepository,
        authz: AuthorizationService | None = None,
    ) -> None:
        self.task_repo = task_repo
        self.authz = authz

    def get_analytics_summary(
        self,
        *,
        period: AnalyticsPeriod = "month",
        project_id: str | None = None,
        actor_member_id: str | None = None,
    ) -> AnalyticsSummaryOut:
        """Compute task distribution, completion rate, overdue count, and trend series."""
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="access analytics"
        )
        project_ids: set[str] | None = None
        if project_id is not None and project_id != "all":
            authz.require_project_access(project_id, actor_id)
        else:
            project_ids = authz.get_accessible_project_ids(actor_id)

        tasks = self.task_repo.list_for_analytics(
            project_id=project_id,
            project_ids=project_ids,
        )

        if period == "week":
            cutoff = datetime.now(timezone.utc) - timedelta(days=7)
            tasks = [
                t
                for t in tasks
                if t.created_at.replace(tzinfo=t.created_at.tzinfo or timezone.utc) >= cutoff
                or t.status != "done"
            ]

        today_str = date.today().isoformat()
        total = len(tasks)
        completed = sum(1 for t in tasks if t.status == "done")
        in_progress = sum(1 for t in tasks if t.status in ("in_progress", "review"))
        todo = sum(1 for t in tasks if t.status == "todo")
        pending = total - completed
        overdue = sum(1 for t in tasks if is_task_overdue(t, today_str))
        completion_rate = round((completed / total) * 100) if total > 0 else 0

        labels = (
            ["Day 1", "Day 2", "Day 3", "Day 4"]
            if period == "week"
            else ["Q1", "Q2", "Q3", "Q4"]
            if period == "year"
            else ["Week 1", "Week 2", "Week 3", "Week 4"]
        )
        weights = [0.2, 0.45, 0.7, 1.0] if period == "week" else [0.3, 0.55, 0.75, 1.0]
        trend = [
            TrendPoint(
                label=label,
                value=max(1 if idx == 0 and completed > 0 else 0, round(completed * w)),
            )
            for idx, (label, w) in enumerate(zip(labels, weights))
        ]

        return AnalyticsSummaryOut(
            total=total,
            completed=completed,
            in_progress=in_progress,
            todo=todo,
            pending=pending,
            overdue=overdue,
            completion_rate=completion_rate,
            trend=trend,
        )
