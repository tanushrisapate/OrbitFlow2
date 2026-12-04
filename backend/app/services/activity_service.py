from app.core.exceptions import NotFoundError
from app.models import Activity, Member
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
    ) -> list[Activity]:
        """List chronological activity feed with optional project, type, and text filters."""
        project_ids: set[str] | None = None
        actor_ids: set[str] | None = None
        if actor_member_id is not None and self.authz is not None:
            if project_id is not None:
                self.authz.require_project_access(project_id, actor_member_id)
            else:
                project_ids = self.authz.get_accessible_project_ids(actor_member_id)
                actor_ids = self.authz.get_accessible_member_ids(actor_member_id)

        return self.activity_repo.list_all(
            project_id=project_id,
            project_ids=project_ids,
            actor_ids=actor_ids,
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
