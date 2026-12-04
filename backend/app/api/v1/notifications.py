from fastapi import APIRouter, Depends

from app.core.dependencies import get_notification_service
from app.models import Notification
from app.schemas import NotificationOut
from app.services import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    service: NotificationService = Depends(get_notification_service),
) -> list[Notification]:
    return service.list_notifications()


@router.patch("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: str,
    service: NotificationService = Depends(get_notification_service),
) -> Notification:
    return service.mark_notification_read(notification_id)


@router.post("/read-all", response_model=list[NotificationOut])
def mark_all_notifications_read(
    service: NotificationService = Depends(get_notification_service),
) -> list[Notification]:
    return service.mark_all_notifications_read()
