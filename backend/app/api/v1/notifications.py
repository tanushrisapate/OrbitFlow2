from fastapi import APIRouter, Depends, Query, Response

from app.core.dependencies import get_current_member_id, get_notification_service
from app.models import Notification
from app.schemas import NotificationOut
from app.services import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    response: Response,
    unread_only: bool | None = Query(default=None, alias="unreadOnly"),
    limit: int | None = Query(default=None, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor_member_id: str = Depends(get_current_member_id),
    service: NotificationService = Depends(get_notification_service),
) -> list[Notification]:
    if hasattr(service, "list_notifications_paginated"):
        items, total = service.list_notifications_paginated(
            actor_member_id=actor_member_id,
            unread_only=unread_only,
            limit=limit,
            offset=offset,
        )
    else:
        items = service.list_notifications(actor_member_id=actor_member_id)
        total = len(items)
    response.headers["X-Total-Count"] = str(total)
    return items


@router.patch("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: str,
    actor_member_id: str = Depends(get_current_member_id),
    service: NotificationService = Depends(get_notification_service),
) -> Notification:
    return service.mark_notification_read(
        notification_id, actor_member_id=actor_member_id
    )


@router.post("/read-all", response_model=list[NotificationOut])
def mark_all_notifications_read(
    actor_member_id: str = Depends(get_current_member_id),
    service: NotificationService = Depends(get_notification_service),
) -> list[Notification]:
    return service.mark_all_notifications_read(actor_member_id=actor_member_id)
