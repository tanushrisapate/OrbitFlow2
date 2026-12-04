from app.core.exceptions import NotFoundError
from app.models import Activity, Member
from app.repositories import ActivityRepository, MemberRepository, NotificationRepository
from app.seed import DEFAULT_OWNER_ID, make_id


class ActivityService:
    """Business logic for activity timeline queries and shared collaboration helpers."""

    def __init__(
        self,
        activity_repo: ActivityRepository,
        member_repo: MemberRepository,
        notification_repo: NotificationRepository,
    ) -> None:
        self.activity_repo = activity_repo
        self.member_repo = member_repo
        self.notification_repo = notification_repo

    def list_activities(
        self,
        *,
        project_id: str | None = None,
        activity_type: str | None = None,
        q: str | None = None,
    ) -> list[Activity]:
        """List chronological activity feed with optional project, type, and text filters."""
        return self.activity_repo.list_all(
            project_id=project_id,
            activity_type=activity_type,
            q=q,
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

    def delete_project_notifications(self, project_ids: set[str]) -> None:
        """Remove notifications tied to deleted project IDs."""
        self.notification_repo.delete_by_project_ids(project_ids)
