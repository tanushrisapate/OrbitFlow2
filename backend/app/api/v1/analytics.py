from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_analytics_service, get_current_member_id
from app.schemas import AnalyticsSummaryOut
from app.services import AnalyticsPeriod, AnalyticsService

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/summary", response_model=AnalyticsSummaryOut)
def get_analytics_summary(
    period: AnalyticsPeriod = Query(default="month"),
    project_id: str | None = Query(default=None, alias="projectId"),
    actor_member_id: str = Depends(get_current_member_id),
    service: AnalyticsService = Depends(get_analytics_service),
) -> AnalyticsSummaryOut:
    return service.get_analytics_summary(
        period=period,
        project_id=project_id,
        actor_member_id=actor_member_id,
    )
