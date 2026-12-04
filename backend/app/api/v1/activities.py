from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_activity_service
from app.models import Activity
from app.schemas import ActivityOut
from app.services import ActivityService

router = APIRouter(prefix="/activities", tags=["Activities"])


@router.get("", response_model=list[ActivityOut])
def list_activities(
    project_id: str | None = Query(default=None, alias="projectId"),
    activity_type: str | None = Query(default=None, alias="type"),
    q: str | None = Query(default=None),
    service: ActivityService = Depends(get_activity_service),
) -> list[Activity]:
    return service.list_activities(
        project_id=project_id,
        activity_type=activity_type,
        q=q,
    )
