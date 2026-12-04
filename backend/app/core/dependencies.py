from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.repositories import (
    ActivityRepository,
    CommentRepository,
    MemberRepository,
    NotificationRepository,
    ProjectRepository,
    SettingsRepository,
    TaskRepository,
    WorkspaceRepository,
)
from app.services import (
    ActivityService,
    AnalyticsService,
    MemberService,
    NotificationService,
    ProjectService,
    SettingsService,
    TaskService,
    WorkspaceService,
)


# --- Repository providers ---
def get_workspace_repository(db: Session = Depends(get_db)) -> WorkspaceRepository:
    return WorkspaceRepository(db)


def get_project_repository(db: Session = Depends(get_db)) -> ProjectRepository:
    return ProjectRepository(db)


def get_task_repository(db: Session = Depends(get_db)) -> TaskRepository:
    return TaskRepository(db)


def get_comment_repository(db: Session = Depends(get_db)) -> CommentRepository:
    return CommentRepository(db)


def get_member_repository(db: Session = Depends(get_db)) -> MemberRepository:
    return MemberRepository(db)


def get_activity_repository(db: Session = Depends(get_db)) -> ActivityRepository:
    return ActivityRepository(db)


def get_notification_repository(db: Session = Depends(get_db)) -> NotificationRepository:
    return NotificationRepository(db)


def get_settings_repository(db: Session = Depends(get_db)) -> SettingsRepository:
    return SettingsRepository(db)


# --- Service providers ---
def get_activity_service(
    activity_repo: ActivityRepository = Depends(get_activity_repository),
    member_repo: MemberRepository = Depends(get_member_repository),
    notification_repo: NotificationRepository = Depends(get_notification_repository),
) -> ActivityService:
    return ActivityService(activity_repo, member_repo, notification_repo)


def get_workspace_service(
    workspace_repo: WorkspaceRepository = Depends(get_workspace_repository),
    project_repo: ProjectRepository = Depends(get_project_repository),
    activity_service: ActivityService = Depends(get_activity_service),
) -> WorkspaceService:
    return WorkspaceService(workspace_repo, project_repo, activity_service)


def get_project_service(
    project_repo: ProjectRepository = Depends(get_project_repository),
    workspace_repo: WorkspaceRepository = Depends(get_workspace_repository),
    activity_service: ActivityService = Depends(get_activity_service),
) -> ProjectService:
    return ProjectService(project_repo, workspace_repo, activity_service)


def get_task_service(
    task_repo: TaskRepository = Depends(get_task_repository),
    project_repo: ProjectRepository = Depends(get_project_repository),
    member_repo: MemberRepository = Depends(get_member_repository),
    comment_repo: CommentRepository = Depends(get_comment_repository),
    activity_service: ActivityService = Depends(get_activity_service),
) -> TaskService:
    return TaskService(task_repo, project_repo, member_repo, comment_repo, activity_service)


def get_member_service(
    member_repo: MemberRepository = Depends(get_member_repository),
    workspace_repo: WorkspaceRepository = Depends(get_workspace_repository),
    task_repo: TaskRepository = Depends(get_task_repository),
    activity_service: ActivityService = Depends(get_activity_service),
) -> MemberService:
    return MemberService(member_repo, workspace_repo, task_repo, activity_service)


def get_analytics_service(
    task_repo: TaskRepository = Depends(get_task_repository),
) -> AnalyticsService:
    return AnalyticsService(task_repo)


def get_notification_service(
    notification_repo: NotificationRepository = Depends(get_notification_repository),
) -> NotificationService:
    return NotificationService(notification_repo)


def get_settings_service(
    settings_repo: SettingsRepository = Depends(get_settings_repository),
    member_repo: MemberRepository = Depends(get_member_repository),
) -> SettingsService:
    return SettingsService(settings_repo, member_repo)
