from fastapi import APIRouter, Depends

from app.core.dependencies import get_current_member_id, get_settings_service
from app.models import UserSettings
from app.schemas import SettingsOut, SettingsUpdate
from app.services import SettingsService

router = APIRouter(prefix="/settings", tags=["Settings"])
dev_router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("", response_model=SettingsOut)
def get_user_settings(
    actor_member_id: str = Depends(get_current_member_id),
    service: SettingsService = Depends(get_settings_service),
) -> UserSettings:
    return service.get_or_create_settings(actor_member_id=actor_member_id)


@router.patch("", response_model=SettingsOut)
def update_user_settings(
    payload: SettingsUpdate,
    actor_member_id: str = Depends(get_current_member_id),
    service: SettingsService = Depends(get_settings_service),
) -> UserSettings:
    return service.update_settings(payload, actor_member_id=actor_member_id)


@dev_router.post("/reset-demo", response_model=SettingsOut)
def reset_demo(
    actor_member_id: str = Depends(get_current_member_id),
    service: SettingsService = Depends(get_settings_service),
) -> UserSettings:
    return service.reset_demo(actor_member_id=actor_member_id)
