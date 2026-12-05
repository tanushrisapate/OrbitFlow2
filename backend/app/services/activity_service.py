from collections.abc import Iterable

from app.core.exceptions import NotFoundError
from app.models import Activity, Member, Notification
from app.repositories import ActivityRepository, MemberRepository, NotificationRepository
from app.seed import DEFAULT_OWNER_ID, make_id
from app.services.authorization_service import AuthorizationService


class ActivityService:
    """Business logic for activity timeline queries and shared collaboration helpers."""

    def __init__(
        self,
        activity_repo: ActivityRepository,
        member_repo: MemberRepository,
        notification_repo: NotificationRepository,
        authz: AuthorizationService | None = None,
    ) -> None:
        self.activity_repo = activity_repo
        self.member_repo = member_repo
        self.notification_repo = notification_repo
        self.authz = authz

    def list_activities(
        self,
        *,
        project_id: str | None = None,
        activity_type: str | None = None,
        q: str | None = None,
        actor_member_id: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Activity]:
        """List chronological activity feed with optional filters and pagination."""
        items, _ = self.list_activities_paginated(
            project_id=project_id,
            activity_type=activity_type,
            q=q,
            actor_member_id=actor_member_id,
            limit=limit,
            offset=offset,
        )
        return items

    def list_activities_paginated(
        self,
        *,
        project_id: str | None = None,
        activity_type: str | None = None,
        q: str | None = None,
        actor_member_id: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[list[Activity], int]:
        """List chronological activity feed and total matching count."""
        project_ids: set[str] | None = None
        actor_ids: set[str] | None = None
        if actor_member_id is not None and self.authz is not None:
            if project_id is not None:
                self.authz.require_project_access(project_id, actor_member_id)
            else:
                project_ids = self.authz.get_accessible_project_ids(actor_member_id)
                actor_ids = self.authz.get_accessible_member_ids(actor_member_id)

        return self.activity_repo.list_all_with_total(
            project_id=project_id,
            project_ids=project_ids,
            actor_ids=actor_ids,
            activity_type=activity_type,
            q=q,
            limit=limit,
            offset=offset,
        )

    def record_activity(
        self,
        *,
        activity_type: str,
        message: str,
        actor_id: str | None = DEFAULT_OWNER_ID,
        project_id: str | None = None,
        task_id: str | None = None,
        comment_text: str | None = None,
        detail: str | None = None,
    ) -> Activity:
        """Create and stage an Activity entry."""
        item = Activity(
            id=make_id("act"),
            type=activity_type,
            actor_id=actor_id,
            project_id=project_id,
            task_id=task_id,
            message=message,
            comment_text=comment_text,
            detail=detail,
        )
        return self.activity_repo.add(item)

    def resolve_members(
        self, member_ids: list[str], fallback_default: bool = False
    ) -> list[Member]:
        """Fetch matching Member rows and reject unknown member IDs."""
        if member_ids:
            unique_ids = list(dict.fromkeys(member_ids))
            members = self.member_repo.list_by_ids(unique_ids)
            if len(members) != len(unique_ids):
                raise NotFoundError("One or more members not found.")
            return members
        if fallback_default:
            owner = self.member_repo.get_by_id(DEFAULT_OWNER_ID) or self.member_repo.get_first()
            return [owner] if owner else []
        return []

    def get_actor_name(self, actor_id: str | None) -> str:
        """Resolve a display name for activity/notification text."""
        if not actor_id:
            return "A teammate"
        member = self.member_repo.get_by_id(actor_id)
        return member.name if member is not None else "A teammate"

    def notify_recipients(
        self,
        *,
        recipient_ids: Iterable[str | None],
        actor_id: str | None,
        title: str,
        target_tab: str = "tasks",
        project_id: str | None = None,
    ) -> list[Notification]:
        """Stage user-specific notifications, excluding the triggering actor."""
        unique_ids = [
            rid
            for rid in dict.fromkeys(recipient_ids)
            if rid and rid != actor_id
        ]
        if not unique_ids:
            return []
        created: list[Notification] = []
        for rid in unique_ids:
            item = Notification(
                id=make_id("n"),
                recipient_id=rid,
                title=title,
                time="Just now",
                read=False,
                target_tab=target_tab,
                project_id=project_id,
            )
            created.append(self.notification_repo.add(item))
        return created

    def delete_project_notifications(self, project_ids: set[str]) -> None:
        """Remove notifications tied to deleted project IDs."""
        self.notification_repo.delete_by_project_ids(project_ids)
