"""Environment-based application settings."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import URL

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Hospital Emergency Resource Coordination API"
    app_env: str = "development"
    app_debug: bool = False
    api_v1_prefix: str = "/api/v1"

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "hospital_emergency"
    postgres_user: str = "postgres"
    postgres_password: str = ""
    database_url: str | None = None

    db_pool_size: int = 20
    db_max_overflow: int = 30
    db_echo: bool = False

    secret_key: str = ""
    session_cookie_name: str = "medcoord_session"
    session_cookie_samesite: str = "lax"
    session_cookie_secure: bool = False
    session_ttl_hours: int = 8
    session_remember_days: int = 7

    # Optional comma-separated list of permitted hospital email domains for staff
    # self-registration (e.g. "hospital.org,hospital.local"). Blank allows any valid email.
    allowed_staff_email_domains: str = ""

    @property
    def staff_email_domains(self) -> tuple[str, ...]:
        """Return normalized lowercase hospital email domains if configured."""
        return tuple(
            d.strip().lower().lstrip("@")
            for d in self.allowed_staff_email_domains.split(",")
            if d.strip()
        )

    # Private medical document uploads (never mounted as public static files)
    private_upload_dir: str = str(BACKEND_ROOT / "private_uploads" / "patient_documents")
    max_document_size_mb: int = 10

    @property
    def private_upload_path(self) -> Path:
        """Resolved private filesystem path for encrypted/protected medical uploads."""
        path = Path(self.private_upload_dir)
        return path if path.is_absolute() else (BACKEND_ROOT / path).resolve()

    @property
    def max_document_size_bytes(self) -> int:
        return max(1, self.max_document_size_mb) * 1024 * 1024

    # Outbox background delivery worker (MED-12)
    outbox_worker_enabled: bool = True
    outbox_poll_interval_seconds: float = 1.0

    # AI Doctor Assistant (server-side only — never exposed to browser)
    ai_assistant_enabled: bool = True
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_timeout_seconds: float = 20.0

    @property
    def is_llm_configured(self) -> bool:
        """True only when AI assistant is enabled and an API key is set."""
        return bool(self.ai_assistant_enabled and self.openai_api_key.strip())

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("[") and raw.endswith("]"):
                import json

                parsed = json.loads(raw)
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [origin.strip() for origin in raw.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        raise ValueError("CORS_ORIGINS must be a comma-separated string or JSON list.")

    @field_validator("api_v1_prefix")
    @classmethod
    def normalize_api_prefix(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith("/"):
            return f"/{cleaned}"
        return cleaned

    def get_database_url(self) -> str:
        """Return the SQLAlchemy PostgreSQL connection URL without logging secrets."""
        if self.database_url:
            return self.database_url

        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password or None,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        ).render_as_string(hide_password=False)

    @property
    def is_db_password_configured(self) -> bool:
        """Check whether credentials have been supplied via env without exposing them."""
        return bool(self.database_url or self.postgres_password)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
