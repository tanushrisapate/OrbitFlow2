from fastapi import APIRouter, Depends, Request, Response, status

from app.core.config import get_settings
from app.core.dependencies import (
    get_auth_service,
    get_current_user,
    rate_limit_auth,
    require_csrf_protection,
)
from app.core.exceptions import UnauthorizedError
from app.models import User
from app.schemas import (
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
    RegisterSessionResponse,
    ResendVerificationRequest,
    ResetPasswordRequest,
    UserResponse,
    VerifyEmailRequest,
)
from app.services import AuthService

router = APIRouter(prefix="/auth", tags=["Auth"])


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        secure=settings.resolved_refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,
        max_age=settings.refresh_token_expire_days * 86400,
        path=settings.refresh_cookie_path,
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path=settings.refresh_cookie_path,
        httponly=True,
        secure=settings.resolved_refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,
    )


def _extract_refresh_token(request: Request) -> str:
    settings = get_settings()
    token = request.cookies.get(settings.refresh_cookie_name)
    if not token:
        raise UnauthorizedError("Refresh token was not provided.")
    return token


@router.post(
    "/register",
    response_model=RegisterResponse | RegisterSessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_auth("register"))],
)
def register(
    payload: RegisterRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> RegisterResponse | RegisterSessionResponse:
    result, raw_refresh = service.register(payload)
    if raw_refresh is not None:
        _set_refresh_cookie(response, raw_refresh)
    return result


@router.post(
    "/verify-email",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_auth("verify_email"))],
)
def verify_email(
    payload: VerifyEmailRequest,
    service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    return service.verify_email(payload)


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_auth("resend_verification"))],
)
def resend_verification(
    payload: ResendVerificationRequest,
    service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    return service.resend_verification(payload)


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_auth("forgot_password"))],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    return service.forgot_password(payload)


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_auth("reset_password"))],
)
def reset_password(
    payload: ResetPasswordRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    result = service.reset_password(payload)
    _clear_refresh_cookie(response)
    return result


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[Depends(rate_limit_auth("login"))],
)
def login(
    payload: LoginRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> AuthResponse:
    result, raw_refresh = service.login(payload)
    _set_refresh_cookie(response, raw_refresh)
    return result


@router.post(
    "/refresh",
    response_model=AuthResponse,
    dependencies=[Depends(require_csrf_protection), Depends(rate_limit_auth("refresh"))],
)
def refresh_tokens(
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> AuthResponse:
    token = _extract_refresh_token(request)
    result, raw_refresh = service.refresh(token)
    _set_refresh_cookie(response, raw_refresh)
    return result


@router.post(
    "/logout",
    response_model=MessageResponse,
    dependencies=[Depends(require_csrf_protection), Depends(rate_limit_auth("logout"))],
)
def logout(
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    token = _extract_refresh_token(request)
    service.logout(token)
    _clear_refresh_cookie(response)
    return MessageResponse(detail="Logged out successfully.")


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user
