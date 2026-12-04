from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Member, UserSettings
from app.schemas import SettingsOut, SettingsUpdate
from app.seed import DEFAULT_OWNER_ID, get_initials

router = APIRouter(prefix="/settings", tags=["Settings"])


def _get_or_create_settings(db: Session) -> UserSettings:
    record = db.get(UserSettings, 1)
    if record is None:
        record = UserSettings(
            id=1,
            user_name="Tanushri Sapate",
            user_email="tanushri@orbitflow.com",
            user_role="Workspace Owner",
            default_view="kanban",
            show_toasts=True,
            compact_cards=False,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
    return record


@router.get("", response_model=SettingsOut)
def get_user_settings(db: Session = Depends(get_db)) -> UserSettings:
    return _get_or_create_settings(db)


@router.patch("", response_model=SettingsOut)
def update_user_settings(
    payload: SettingsUpdate,
    db: Session = Depends(get_db),
) -> UserSettings:
    record = _get_or_create_settings(db)
    if payload.user_name is not None:
        record.user_name = payload.user_name
    if payload.user_email is not None:
        record.user_email = str(payload.user_email).strip().lower()
    if payload.user_role is not None:
        record.user_role = payload.user_role.strip() or "Workspace Owner"
    if payload.default_view is not None:
        record.default_view = payload.default_view
    if payload.show_toasts is not None:
        record.show_toasts = payload.show_toasts
    if payload.compact_cards is not None:
        record.compact_cards = payload.compact_cards

    if payload.user_name is not None or payload.user_email is not None:
        owner = db.get(Member, DEFAULT_OWNER_ID)
        if owner is not None:
            owner.name = record.user_name
            owner.initials = get_initials(record.user_name)
            owner.email = record.user_email

    db.commit()
    db.refresh(record)
    return record
