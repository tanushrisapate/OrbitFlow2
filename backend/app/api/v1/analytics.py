from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Task
from app.schemas import AnalyticsSummaryOut, TrendPoint

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def _is_overdue(task: Task, today_str: str) -> bool:
    return bool(task.due_date) and task.status != "done" and task.due_date < today_str


@router.get("/summary", response_model=AnalyticsSummaryOut)
def get_analytics_summary(
    period: Literal["week", "month", "year"] = Query(default="month"),
    project_id: str | None = Query(default=None, alias="projectId"),
    db: Session = Depends(get_db),
) -> AnalyticsSummaryOut:
    stmt = select(Task)
    if project_id and project_id != "all":
        stmt = stmt.where(Task.project_id == project_id)
    tasks = list(db.scalars(stmt))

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
    overdue = sum(1 for t in tasks if _is_overdue(t, today_str))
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
