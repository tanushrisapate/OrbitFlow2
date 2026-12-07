from contextlib import asynccontextmanager
import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import build_api_router
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.exceptions import register_exception_handlers
from app.core.rate_limit import SlidingWindowRateLimiter
from app.schemas import HealthResponse
from app.seed import seed_demo_data
from app.services import build_email_provider


def _configure_safe_logging(level_name: str) -> logging.Logger:
    level = getattr(logging, level_name.upper(), logging.INFO)
    logger = logging.getLogger("orbitflow")
    logger.setLevel(level)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
        )
        logger.addHandler(handler)
    return logger


def create_app(init_db_on_startup: bool = True) -> FastAPI:
    settings = get_settings()
    logger = _configure_safe_logging(settings.log_level)

    @asynccontextmanager
    async def app_lifespan(_app: FastAPI):
        if init_db_on_startup and settings.is_development:
            Base.metadata.create_all(bind=engine)
            if settings.resolved_auto_seed_demo:
                with SessionLocal() as db:
                    seed_demo_data(db)
        yield

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs" if settings.is_development else None,
        redoc_url="/redoc" if settings.is_development else None,
        openapi_url="/openapi.json" if settings.is_development else None,
        lifespan=app_lifespan,
    )
    app.state.auth_rate_limiter = SlidingWindowRateLimiter(
        max_requests=settings.auth_rate_limit_max_requests,
        window_seconds=settings.auth_rate_limit_window_seconds,
        trust_proxy_headers=settings.trust_proxy_headers,
    )
    app.state.email_provider = build_email_provider(settings)

    @app.middleware("http")
    async def security_and_audit_middleware(request: Request, call_next):
        started = time.monotonic()
        response = await call_next(request)
        duration_ms = int((time.monotonic() - started) * 1000)

        # Log only safe metadata (never Authorization headers, cookies, bodies, or query params)
        logger.info("%s %s -> %s (%dms)", request.method, request.url.path, response.status_code, duration_ms)

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.url.path.startswith(f"{settings.api_v1_prefix}/auth"):
            response.headers.setdefault("Cache-Control", "no-store")
        if not settings.is_development or request.url.scheme == "https":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept", "X-Requested-With"],
        expose_headers=["X-Total-Count"],
    )

    app.include_router(build_api_router(settings), prefix=settings.api_v1_prefix)
    register_exception_handlers(app)

    @app.get("/health", response_model=HealthResponse, tags=["Health"])
    def root_health() -> HealthResponse:
        return HealthResponse(status="ok")

    return app


app = create_app()
