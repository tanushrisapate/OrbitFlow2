from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.models import User
from app.repositories import (
    ActivityRepository,
    CommentRepository,
    EmailVerificationTokenRepository,
    MemberRepository,
    NotificationRepository,
    PasswordResetTokenRepository,
    ProjectRepository,
    RefreshTokenRepository,
    SettingsRepository,
    TaskRepository,
    UserRepository,
    WorkspaceRepository,
)
from app.services import (
    ActivityService,
    AnalyticsService,
    AuthService,
    AuthorizationService,
    DashboardService,
    EmailService,
    MemberService,
    NotificationService,
    ProjectService,
    SettingsService,
    TaskService,
    WorkspaceService,
    build_email_provider,
)

bearer_scheme = HTTPBearer(auto_error=False)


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


def get_user_repository(db: Session = Depends(get_db)) -> UserRepository:
    return UserRepository(db)


def get_refresh_token_repository(db: Session = Depends(get_db)) -> RefreshTokenRepository:
    return RefreshTokenRepository(db)


def get_email_verification_token_repository(
    db: Session = Depends(get_db),
) -> EmailVerificationTokenRepository:
    return EmailVerificationTokenRepository(db)


def get_password_reset_token_repository(
    db: Session = Depends(get_db),
) -> PasswordResetTokenRepository:
    return PasswordResetTokenRepository(db)


# --- Service providers ---
def get_authorization_service(
    workspace_repo: WorkspaceRepository = Depends(get_workspace_repository),
    project_repo: ProjectRepository = Depends(get_project_repository),
    task_repo: TaskRepository = Depends(get_task_repository),
    member_repo: MemberRepository = Depends(get_member_repository),
    user_repo: UserRepository = Depends(get_user_repository),
) -> AuthorizationService:
    return AuthorizationService(
        workspace_repo, project_repo, task_repo, member_repo, user_repo
    )


def get_activity_service(
    activity_repo: ActivityRepository = Depends(get_activity_repository),
    member_repo: MemberRepository = Depends(get_member_repository),
    notification_repo: NotificationRepository = Depends(get_notification_repository),
    authz: AuthorizationService = Depends(get_authorization_service),
) -> ActivityService:
    return ActivityService(activity_repo, member_repo, notification_repo, authz)


def get_email_service(request: Request) -> EmailService:
    provider = getattr(request.app.state, "email_provider", None)
    if provider is None:
        provider = build_email_provider(get_settings())
        request.app.state.email_provider = provider
    return EmailService(provider)


def get_workspace_service(
    workspace_repo: WorkspaceRepository = Depends(get_workspace_repository),
    project_repo: ProjectRepository = Depends(get_project_repository),
    activity_service: ActivityService = Depends(get_activity_service),
    authz: AuthorizationService = Depends(get_authorization_service),
    member_repo: MemberRepository = Depends(get_member_repository),
    task_repo: TaskRepository = Depends(get_task_repository),
    email_service: EmailService = Depends(get_email_service),
) -> WorkspaceService:
    return WorkspaceService(
        workspace_repo,
        project_repo,
        activity_service,
        authz,
        member_repo,
        task_repo,
        email_service,
    )


def get_project_service(
    project_repo: ProjectRepository = Depends(get_project_repository),
    workspace_repo: WorkspaceRepository = Depends(get_workspace_repository),
    activity_service: ActivityService = Depends(get_activity_service),
    authz: AuthorizationService = Depends(get_authorization_service),
    member_repo: MemberRepository = Depends(get_member_repository),
    task_repo: TaskRepository = Depends(get_task_repository),
) -> ProjectService:
    return ProjectService(
        project_repo,
        workspace_repo,
        activity_service,
        authz,
        member_repo,
        task_repo,
    )


def get_task_service(
    task_repo: TaskRepository = Depends(get_task_repository),
    project_repo: ProjectRepository = Depends(get_project_repository),
    member_repo: MemberRepository = Depends(get_member_repository),
    comment_repo: CommentRepository = Depends(get_comment_repository),
    activity_service: ActivityService = Depends(get_activity_service),
    authz: AuthorizationService = Depends(get_authorization_service),
) -> TaskService:
    return TaskService(
        task_repo, project_repo, member_repo, comment_repo, activity_service, authz
    )


def get_member_service(
    member_repo: MemberRepository = Depends(get_member_repository),
    workspace_repo: WorkspaceRepository = Depends(get_workspace_repository),
    task_repo: TaskRepository = Depends(get_task_repository),
    activity_service: ActivityService = Depends(get_activity_service),
    authz: AuthorizationService = Depends(get_authorization_service),
) -> MemberService:
    return MemberService(member_repo, workspace_repo, task_repo, activity_service, authz)


def get_analytics_service(
    task_repo: TaskRepository = Depends(get_task_repository),
    project_repo: ProjectRepository = Depends(get_project_repository),
    authz: AuthorizationService = Depends(get_authorization_service),
) -> AnalyticsService:
    return AnalyticsService(task_repo, authz, project_repo)


def get_dashboard_service(
    task_repo: TaskRepository = Depends(get_task_repository),
    project_repo: ProjectRepository = Depends(get_project_repository),
    member_repo: MemberRepository = Depends(get_member_repository),
    activity_service: ActivityService = Depends(get_activity_service),
    authz: AuthorizationService = Depends(get_authorization_service),
) -> DashboardService:
    return DashboardService(task_repo, project_repo, member_repo, activity_service, authz)


def get_notification_service(
    notification_repo: NotificationRepository = Depends(get_notification_repository),
    authz: AuthorizationService = Depends(get_authorization_service),
) -> NotificationService:
    return NotificationService(notification_repo, authz)


def get_settings_service(
    settings_repo: SettingsRepository = Depends(get_settings_repository),
    member_repo: MemberRepository = Depends(get_member_repository),
    user_repo: UserRepository = Depends(get_user_repository),
    authz: AuthorizationService = Depends(get_authorization_service),
) -> SettingsService:
    return SettingsService(settings_repo, member_repo, user_repo, authz)


def get_auth_service(
    user_repo: UserRepository = Depends(get_user_repository),
    refresh_token_repo: RefreshTokenRepository = Depends(get_refresh_token_repository),
    member_repo: MemberRepository = Depends(get_member_repository),
    activity_service: ActivityService = Depends(get_activity_service),
    verification_token_repo: EmailVerificationTokenRepository = Depends(
        get_email_verification_token_repository
    ),
    password_reset_token_repo: PasswordResetTokenRepository = Depends(
        get_password_reset_token_repository
    ),
    email_service: EmailService = Depends(get_email_service),
) -> AuthService:
    return AuthService(
        user_repo,
        refresh_token_repo,
        member_repo,
        activity_service,
        verification_token_repo,
        password_reset_token_repo,
        email_service,
    )


# --- Authentication dependencies ---
def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    auth_service: AuthService = Depends(get_auth_service),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Authentication credentials were not provided.")
    return auth_service.get_user_from_access_token(credentials.credentials)


def get_current_member_id(
    current_user: User = Depends(get_current_user),
) -> str:
    if not current_user.member_id:
        raise ForbiddenError("User account is not linked to a team member profile.")
    return current_user.member_id


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    auth_service: AuthService = Depends(get_auth_service),
) -> User | None:
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    return auth_service.get_user_from_access_token(credentials.credentials)


def rate_limit_auth(scope: str):
    """Return a FastAPI dependency enforcing auth endpoint rate limiting."""

    def _dependency(request: Request) -> None:
        limiter = getattr(request.app.state, "auth_rate_limiter", None)
        if limiter is not None:
            limiter.check(request, scope)

    return _dependency


def require_csrf_protection(request: Request) -> None:
    """Validate trusted Origin and X-Requested-With header on cookie-authenticated endpoints."""
    settings = get_settings()
    origin = (request.headers.get("origin") or "").strip().rstrip("/").lower()
    allowed_origins = {
        item.strip().rstrip("/").lower()
        for item in settings.cors_origin_list
        if item.strip() and item.strip() != "*"
    }
    if not origin or origin not in allowed_origins:
        raise ForbiddenError("Cross-site request rejected: untrusted or missing Origin.")

    requested_with = (request.headers.get("x-requested-with") or "").strip()
    if requested_with != "XMLHttpRequest":
        raise ForbiddenError("Missing or invalid X-Requested-With header.")
