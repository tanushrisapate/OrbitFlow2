from app.core.exceptions import NotFoundError
from app.models import Notification
from app.repositories import NotificationRepository


class NotificationService:
    """Business logic for notification listing and read-state transitions."""

    def __init__(self, notification_repo: NotificationRepository) -> None:
        self.notification_repo = notification_repo

    def list_notifications(self) -> list[Notification]:
        return self.notification_repo.list_all()

    def mark_notification_read(self, notification_id: str) -> Notification:
        item = self.notification_repo.get_by_id(notification_id)
        if item is None:
            raise NotFoundError("Notification not found.")
        item.read = True
        self.notification_repo.commit()
        self.notification_repo.refresh(item)
        return item

    def mark_all_notifications_read(self) -> list[Notification]:
        self.notification_repo.mark_all_read()
        self.notification_repo.commit()
        return self.notification_repo.list_all()
