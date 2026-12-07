from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_analytics_service, get_current_member_id
from app.schemas import (
    AnalyticsSummaryOut,
    CompletionTrendOut,
    MemberWorkloadOut,
    OverdueAnalysisOut,
    ProjectPerformanceOut,
    TaskDistributionOut,
)
from app.services import AnalyticsPeriod, AnalyticsService, ProjectPerfSort

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/summary", response_model=AnalyticsSummaryOut)
def get_analytics_summary(
    period: AnalyticsPeriod = Query(default="month"),
    project_id: str | None = Query(default=None, alias="projectId"),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    reference_date: str | None = Query(default=None, alias="referenceDate"),
    actor_member_id: str = Depends(get_current_member_id),
    service: AnalyticsService = Depends(get_analytics_service),
) -> AnalyticsSummaryOut:
    return service.get_analytics_summary(
        period=period,
        project_id=project_id,
        start_date=start_date,
        end_date=end_date,
        reference_date=reference_date,
        actor_member_id=actor_member_id,
    )


@router.get("/completion-trend", response_model=CompletionTrendOut)
def get_completion_trend(
    period: AnalyticsPeriod = Query(default="month"),
    project_id: str | None = Query(default=None, alias="projectId"),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    reference_date: str | None = Query(default=None, alias="referenceDate"),
    actor_member_id: str = Depends(get_current_member_id),
    service: AnalyticsService = Depends(get_analytics_service),
) -> CompletionTrendOut:
    return service.get_completion_trend(
        period=period,
        project_id=project_id,
        start_date=start_date,
        end_date=end_date,
        reference_date=reference_date,
        actor_member_id=actor_member_id,
    )


@router.get("/task-distribution", response_model=TaskDistributionOut)
def get_task_distribution(
    period: AnalyticsPeriod = Query(default="month"),
    project_id: str | None = Query(default=None, alias="projectId"),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    reference_date: str | None = Query(default=None, alias="referenceDate"),
    actor_member_id: str = Depends(get_current_member_id),
    service: AnalyticsService = Depends(get_analytics_service),
) -> TaskDistributionOut:
    return service.get_task_distribution(
        period=period,
        project_id=project_id,
        start_date=start_date,
        end_date=end_date,
        reference_date=reference_date,
        actor_member_id=actor_member_id,
    )


@router.get("/project-performance", response_model=ProjectPerformanceOut)
def get_project_performance(
    period: AnalyticsPeriod = Query(default="month"),
    project_id: str | None = Query(default=None, alias="projectId"),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    reference_date: str | None = Query(default=None, alias="referenceDate"),
    sort_by: ProjectPerfSort = Query(default="highest_completion", alias="sortBy"),
    actor_member_id: str = Depends(get_current_member_id),
    service: AnalyticsService = Depends(get_analytics_service),
) -> ProjectPerformanceOut:
    return service.get_project_performance(
        period=period,
        project_id=project_id,
        start_date=start_date,
        end_date=end_date,
        reference_date=reference_date,
        sort_by=sort_by,
        actor_member_id=actor_member_id,
    )


@router.get("/member-workload", response_model=MemberWorkloadOut)
def get_member_workload(
    period: AnalyticsPeriod = Query(default="month"),
    project_id: str | None = Query(default=None, alias="projectId"),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    reference_date: str | None = Query(default=None, alias="referenceDate"),
    actor_member_id: str = Depends(get_current_member_id),
    service: AnalyticsService = Depends(get_analytics_service),
) -> MemberWorkloadOut:
    return service.get_member_workload(
        period=period,
        project_id=project_id,
        start_date=start_date,
        end_date=end_date,
        reference_date=reference_date,
        actor_member_id=actor_member_id,
    )


@router.get("/overdue-analysis", response_model=OverdueAnalysisOut)
def get_overdue_analysis(
    period: AnalyticsPeriod = Query(default="month"),
    project_id: str | None = Query(default=None, alias="projectId"),
    start_date: str | None = Query(default=None, alias="startDate"),
    end_date: str | None = Query(default=None, alias="endDate"),
    reference_date: str | None = Query(default=None, alias="referenceDate"),
    actor_member_id: str = Depends(get_current_member_id),
    service: AnalyticsService = Depends(get_analytics_service),
) -> OverdueAnalysisOut:
    return service.get_overdue_analysis(
        period=period,
        project_id=project_id,
        start_date=start_date,
        end_date=end_date,
        reference_date=reference_date,
        actor_member_id=actor_member_id,
    )
