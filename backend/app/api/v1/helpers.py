from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Activity, Member, Notification
from app.seed import DEFAULT_OWNER_ID, make_id


def record_activity(
    db: Session,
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
    db.add(item)
    return item


def resolve_members(db: Session, member_ids: list[str], fallback_default: bool = False) -> list[Member]:
    """Fetch matching Member rows; optionally fall back to the default owner."""
    if member_ids:
        members = list(db.scalars(select(Member).where(Member.id.in_(member_ids))))
        if members or not fallback_default:
            return members
    if fallback_default:
        owner = db.get(Member, DEFAULT_OWNER_ID) or db.scalar(select(Member).limit(1))
        return [owner] if owner else []
    return []


def delete_project_notifications(db: Session, project_ids: set[str]) -> None:
    """Remove notifications tied to deleted project IDs."""
    if not project_ids:
        return
    stale = db.scalars(select(Notification).where(Notification.project_id.in_(project_ids)))
    for item in stale:
        db.delete(item)
