from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Activity
from app.schemas import ActivityOut

router = APIRouter(prefix="/activities", tags=["Activities"])


@router.get("", response_model=list[ActivityOut])
def list_activities(
    project_id: str | None = Query(default=None, alias="projectId"),
    activity_type: str | None = Query(default=None, alias="type"),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[Activity]:
    stmt = select(Activity).order_by(Activity.created_at.desc())
    if project_id:
        stmt = stmt.where(Activity.project_id == project_id)
    if activity_type:
        stmt = stmt.where(Activity.type == activity_type)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Activity.message.ilike(pattern),
                Activity.detail.ilike(pattern),
                Activity.comment_text.ilike(pattern),
            )
        )
    return list(db.scalars(stmt))
