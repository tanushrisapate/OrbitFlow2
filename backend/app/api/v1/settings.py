from fastapi import APIRouter, Depends

from app.core.dependencies import get_settings_service
from app.models import UserSettings
from app.schemas import SettingsOut, SettingsUpdate
from app.services import SettingsService

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("", response_model=SettingsOut)
def get_user_settings(
    service: SettingsService = Depends(get_settings_service),
) -> UserSettings:
    return service.get_or_create_settings()


@router.patch("", response_model=SettingsOut)
def update_user_settings(
    payload: SettingsUpdate,
    service: SettingsService = Depends(get_settings_service),
) -> UserSettings:
    return service.update_settings(payload)


@router.post("/reset-demo", response_model=SettingsOut)
def reset_demo(
    service: SettingsService = Depends(get_settings_service),
) -> UserSettings:
    return service.reset_demo()
