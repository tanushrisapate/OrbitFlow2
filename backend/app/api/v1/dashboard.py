from fastapi import APIRouter, Depends, Query, Response

from app.core.dependencies import get_current_member_id, get_dashboard_service
from app.schemas import (
    DashboardActivityOut,
    DashboardProjectOut,
    DashboardSummaryOut,
    DashboardTaskFilter,
    DashboardTaskOut,
)
from app.services import DashboardService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(
    workspace_id: str | None = Query(default=None, alias="workspaceId"),
    reference_date: str | None = Query(default=None, alias="referenceDate"),
    actor_member_id: str = Depends(get_current_member_id),
    service: DashboardService = Depends(get_dashboard_service),
) -> DashboardSummaryOut:
    return service.get_summary(
        workspace_id=workspace_id,
        reference_date=reference_date,
        actor_member_id=actor_member_id,
    )


@router.get("/my-tasks", response_model=list[DashboardTaskOut])
def get_dashboard_my_tasks(
    response: Response,
    workspace_id: str | None = Query(default=None, alias="workspaceId"),
    task_filter: DashboardTaskFilter = Query(default="all", alias="filter"),
    reference_date: str | None = Query(default=None, alias="referenceDate"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor_member_id: str = Depends(get_current_member_id),
    service: DashboardService = Depends(get_dashboard_service),
) -> list[DashboardTaskOut]:
    items, total = service.list_my_tasks(
        workspace_id=workspace_id,
        task_filter=task_filter,
        reference_date=reference_date,
        actor_member_id=actor_member_id,
        limit=limit,
        offset=offset,
    )
    response.headers["X-Total-Count"] = str(total)
    return items


@router.get("/my-projects", response_model=list[DashboardProjectOut])
def get_dashboard_my_projects(
    workspace_id: str | None = Query(default=None, alias="workspaceId"),
    reference_date: str | None = Query(default=None, alias="referenceDate"),
    actor_member_id: str = Depends(get_current_member_id),
    service: DashboardService = Depends(get_dashboard_service),
) -> list[DashboardProjectOut]:
    return service.list_my_projects(
        workspace_id=workspace_id,
        reference_date=reference_date,
        actor_member_id=actor_member_id,
    )


@router.get("/recent-activity", response_model=list[DashboardActivityOut])
def get_dashboard_recent_activity(
    workspace_id: str | None = Query(default=None, alias="workspaceId"),
    limit: int = Query(default=8, ge=1, le=50),
    actor_member_id: str = Depends(get_current_member_id),
    service: DashboardService = Depends(get_dashboard_service),
) -> list[DashboardActivityOut]:
    return service.list_recent_activity(
        workspace_id=workspace_id,
        actor_member_id=actor_member_id,
        limit=limit,
    )
