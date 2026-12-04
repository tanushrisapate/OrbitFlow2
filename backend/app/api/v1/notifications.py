from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Notification
from app.schemas import NotificationOut

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(db: Session = Depends(get_db)) -> list[Notification]:
    return list(db.scalars(select(Notification).order_by(Notification.created_at.desc())))


@router.patch("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: str,
    db: Session = Depends(get_db),
) -> Notification:
    item = db.get(Notification, notification_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )
    item.read = True
    db.commit()
    db.refresh(item)
    return item


@router.post("/read-all", response_model=list[NotificationOut])
def mark_all_notifications_read(db: Session = Depends(get_db)) -> list[Notification]:
    db.execute(update(Notification).values(read=True))
    db.commit()
    return list(db.scalars(select(Notification).order_by(Notification.created_at.desc())))
