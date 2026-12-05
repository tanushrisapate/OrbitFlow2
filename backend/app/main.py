from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import build_api_router
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.exceptions import register_exception_handlers
from app.core.rate_limit import SlidingWindowRateLimiter
from app.schemas import HealthResponse
from app.seed import seed_demo_data


def create_app(init_db_on_startup: bool = True) -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def app_lifespan(_app: FastAPI):
        if init_db_on_startup:
            Base.metadata.create_all(bind=engine)
            if settings.auto_seed_demo:
                with SessionLocal() as db:
                    seed_demo_data(db)
        yield

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=app_lifespan,
    )
    app.state.auth_rate_limiter = SlidingWindowRateLimiter(
        max_requests=settings.auth_rate_limit_max_requests,
        window_seconds=settings.auth_rate_limit_window_seconds,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
        expose_headers=["X-Total-Count"],
    )

    app.include_router(build_api_router(settings), prefix=settings.api_v1_prefix)
    register_exception_handlers(app)

    @app.get("/health", response_model=HealthResponse, tags=["Health"])
    def root_health() -> HealthResponse:
        return HealthResponse(status="ok")

    return app


app = create_app()
