from fastapi import APIRouter

from app.api.v1 import (
    activities,
    analytics,
    auth,
    dashboard,
    health,
    members,
    notifications,
    projects,
    settings,
    tasks,
    workspaces,
)
from app.core.config import Settings, get_settings


def build_api_router(app_settings: Settings | None = None) -> APIRouter:
    resolved_settings = app_settings or get_settings()
    router = APIRouter()
    router.include_router(health.router)
    router.include_router(auth.router)
    router.include_router(workspaces.router)
    router.include_router(projects.router)
    router.include_router(tasks.router)
    router.include_router(members.router)
    router.include_router(activities.router)
    router.include_router(dashboard.router)
    router.include_router(analytics.router)
    router.include_router(notifications.router)
    router.include_router(settings.router)
    if resolved_settings.is_development:
        router.include_router(settings.dev_router)
    return router


api_router = build_api_router()
