from app.core.exceptions import ForbiddenError, NotFoundError
from app.models import Notification
from app.repositories import NotificationRepository
from app.services.authorization_service import AuthorizationService, require_actor_authz


class NotificationService:
    """Business logic for user-scoped notification listing and read-state transitions."""

    def __init__(
        self,
        notification_repo: NotificationRepository,
        authz: AuthorizationService | None = None,
    ) -> None:
        self.notification_repo = notification_repo
        self.authz = authz

    def list_notifications(
        self,
        *,
        actor_member_id: str | None = None,
        unread_only: bool | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Notification]:
        items, _ = self.list_notifications_paginated(
            actor_member_id=actor_member_id,
            unread_only=unread_only,
            limit=limit,
            offset=offset,
        )
        return items

    def list_notifications_paginated(
        self,
        *,
        actor_member_id: str | None = None,
        unread_only: bool | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[list[Notification], int]:
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="list notifications"
        )
        project_ids = authz.get_accessible_project_ids(actor_id)
        return self.notification_repo.list_by_recipient_with_total(
            actor_id,
            project_ids=project_ids,
            unread_only=unread_only,
            limit=limit,
            offset=offset,
        )

    def mark_notification_read(
        self, notification_id: str, *, actor_member_id: str | None = None
    ) -> Notification:
        actor_id, authz = require_actor_authz(
            actor_member_id, self.authz, action="update notifications"
        )
        item = self.notification_repo.get_by_id(notification_id)
        if item is None:
            raise NotFoundError("Notification not found.")
        if item.recipient_id != actor_id:
            raise ForbiddenError("You do not have access to this notification.")
        if item.project_id not in (None, "", "all"):
            authz.require_project_access(item.project_id, actor_id)
        item.read = True
        self.notification_repo.commit()
        self.notification_repo.refresh(item)
        return item

    def mark_all_notifications_read(
        self, *, actor_member_id: str | None = None
    ) -> list[Notification]:
        actor_id, _ = require_actor_authz(
            actor_member_id, self.authz, action="update notifications"
        )
        self.notification_repo.mark_all_read_for_recipient(actor_id)
        self.notification_repo.commit()
        return self.list_notifications(actor_member_id=actor_id)
