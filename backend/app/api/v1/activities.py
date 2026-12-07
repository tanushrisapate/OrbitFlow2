from fastapi import APIRouter, Depends, Query, Response

from app.core.dependencies import get_activity_service, get_current_member_id
from app.models import Activity
from app.schemas import ActivityOut
from app.services import ActivityService

router = APIRouter(prefix="/activities", tags=["Activities"])


@router.get("", response_model=list[ActivityOut])
def list_activities(
    response: Response,
    project_id: str | None = Query(default=None, alias="projectId"),
    workspace_id: str | None = Query(default=None, alias="workspaceId"),
    activity_type: str | None = Query(default=None, alias="type"),
    q: str | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor_member_id: str = Depends(get_current_member_id),
    service: ActivityService = Depends(get_activity_service),
) -> list[Activity]:
    if hasattr(service, "list_activities_paginated"):
        items, total = service.list_activities_paginated(
            project_id=project_id,
            workspace_id=workspace_id,
            activity_type=activity_type,
            q=q,
            actor_member_id=actor_member_id,
            limit=limit,
            offset=offset,
        )
    else:
        items = service.list_activities(
            project_id=project_id,
            workspace_id=workspace_id,
            activity_type=activity_type,
            q=q,
            actor_member_id=actor_member_id,
        )
        total = len(items)
    response.headers["X-Total-Count"] = str(total)
    return items
