from fastapi import APIRouter

from app.api.v1 import (
    activities,
    analytics,
    auth,
    health,
    members,
    notifications,
    projects,
    settings,
    tasks,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(workspaces.router)
api_router.include_router(projects.router)
api_router.include_router(tasks.router)
api_router.include_router(members.router)
api_router.include_router(activities.router)
api_router.include_router(analytics.router)
api_router.include_router(notifications.router)
api_router.include_router(settings.router)
