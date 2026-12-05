from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]

WEAK_SECRET_VALUES = {
    "",
    "secret",
    "changeme",
    "replace-with-a-long-random-secret",
    "orbitflow-dev-secret-key-change-in-production",
}


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or .env."""

    app_name: str = "Orbit Flow API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173"
    database_url: str = f"sqlite:///{(BASE_DIR / 'orbitflow.db').as_posix()}"
    secret_key: str = "dev-only-secret-key-not-for-production-use-32chars"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    refresh_cookie_name: str = "orbitflow_refresh_token"
    refresh_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    refresh_cookie_secure: bool | None = None
    refresh_cookie_path: str = "/api/v1/auth"
    auth_rate_limit_max_requests: int = 10
    auth_rate_limit_window_seconds: int = 60
    trust_proxy_headers: bool = False
    frontend_base_url: str = "http://localhost:5173"
    email_verification_expire_hours: int = 24
    password_reset_expire_minutes: int = 20
    email_provider: Literal["local", "memory", "smtp"] = "local"
    email_local_outbox_dir: str = str(BASE_DIR / ".dev_emails")
    email_from: str = "no-reply@orbitflow.local"
    email_from_name: str = "Orbit Flow"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    smtp_timeout_seconds: int = 10
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800
    db_ssl_mode: Literal["disable", "allow", "prefer", "require", "verify-ca", "verify-full"] | None = None
    log_level: str = "INFO"
    auto_seed_demo: bool | None = None

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def is_development(self) -> bool:
        return self.app_env.strip().lower() in {"development", "dev", "local", "test"}

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def resolved_refresh_cookie_secure(self) -> bool:
        if self.refresh_cookie_secure is not None:
            return self.refresh_cookie_secure
        return self.app_env.strip().lower() == "production"

    @property
    def resolved_auto_seed_demo(self) -> bool:
        if not self.is_development:
            return False
        return True if self.auto_seed_demo is None else self.auto_seed_demo

    @property
    def sqlalchemy_database_url(self) -> str:
        """Normalize postgresql:// URLs to use the installed psycopg v3 driver."""
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql+psycopg://", 1)
        return self.database_url

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        if self.app_env.strip().lower() == "production":
            if self.secret_key in WEAK_SECRET_VALUES or len(self.secret_key) < 32:
                raise ValueError(
                    "SECRET_KEY must be at least 32 characters and not a placeholder in production."
                )
            origins = self.cors_origin_list
            if not origins or "*" in origins:
                raise ValueError(
                    "CORS_ORIGINS must specify explicit trusted origins (no '*') in production."
                )
            if self.refresh_cookie_secure is False:
                raise ValueError("REFRESH_COOKIE_SECURE cannot be disabled in production.")
            if self.refresh_cookie_samesite == "none" and not self.resolved_refresh_cookie_secure:
                raise ValueError("SameSite=None requires Secure=True cookies.")
            if self.auto_seed_demo is True:
                raise ValueError("AUTO_SEED_DEMO must be disabled in production.")
            if self.email_provider != "smtp":
                raise ValueError(
                    "EMAIL_PROVIDER must be set to 'smtp' in production."
                )
            if not self.smtp_host.strip() or not self.email_from.strip():
                raise ValueError(
                    "SMTP_HOST and EMAIL_FROM must be configured in production."
                )
            if not (self.smtp_use_tls or self.smtp_use_ssl):
                raise ValueError(
                    "SMTP_USE_TLS or SMTP_USE_SSL must be enabled in production."
                )
            parsed_frontend = urlparse(self.frontend_base_url.strip())
            frontend_origin = (
                f"{parsed_frontend.scheme}://{parsed_frontend.netloc}"
                if parsed_frontend.scheme and parsed_frontend.netloc
                else ""
            )
            if (
                parsed_frontend.scheme != "https"
                or not parsed_frontend.netloc
                or parsed_frontend.query
                or parsed_frontend.fragment
                or parsed_frontend.hostname in {"localhost", "127.0.0.1"}
            ):
                raise ValueError(
                    "FRONTEND_BASE_URL must be a valid non-local HTTPS URL in production."
                )
            if frontend_origin not in origins:
                raise ValueError(
                    "FRONTEND_BASE_URL origin must be included in CORS_ORIGINS in production."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
