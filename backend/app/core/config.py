"""Application configuration settings."""

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    The EAI_ prefixed forms are the primary source for production credentials,
    but plain env vars (no prefix) are also accepted for all non-admin settings
    so that Docker Compose service env vars and the project .env are honored
    directly. Admin credentials keep the EAI_ prefix only, since they must be
    overridden explicitly in production.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
    )

    # Application
    app_name: str = "EnterpriseGenAI"
    debug: bool = Field(
        False,
        validation_alias=AliasChoices("DEBUG", "EAI_DEBUG"),
    )

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    # Database
    database_url: str = Field(
        "postgresql+psycopg2://postgres:postgres@localhost:5432/enterprisegenai",
        validation_alias=AliasChoices("DATABASE_URL", "EAI_DATABASE_URL"),
    )

    # Qdrant
    qdrant_host: str = Field(
        "localhost",
        validation_alias=AliasChoices("QDRANT_HOST", "EAI_QDRANT_HOST"),
    )
    qdrant_port: int = Field(
        6333,
        validation_alias=AliasChoices("QDRANT_PORT", "EAI_QDRANT_PORT"),
    )
    qdrant_api_key: str = Field(
        "",
        validation_alias=AliasChoices("QDRANT_API_KEY", "EAI_QDRANT_API_KEY"),
    )

    # Security
    secret_key: str = Field(
        "change-this-in-production-minimum-32-chars",
        validation_alias=AliasChoices("SECRET_KEY", "EAI_SECRET_KEY"),
    )
    algorithm: str = Field(
        "HS256",
        validation_alias=AliasChoices("ALGORITHM", "EAI_ALGORITHM"),
    )
    access_token_expire_minutes: int = Field(
        60,
        validation_alias=AliasChoices(
            "ACCESS_TOKEN_EXPIRE_MINUTES",
            "EAI_ACCESS_TOKEN_EXPIRE_MINUTES",
        ),
    )
    refresh_token_expire_days: int = Field(
        30,
        validation_alias=AliasChoices(
            "REFRESH_TOKEN_EXPIRE_DAYS",
            "EAI_REFRESH_TOKEN_EXPIRE_DAYS",
        ),
    )

    # LLM
    default_llm_provider: str = "local"
    default_model_name: str = "claude-3-5-sonnet-20240620"
    ollama_base_url: str = "http://localhost:11434"
    ollama_default_model: str = "llama3.1:8b"

    # RAG
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimension: int = 384
    chunk_size: int = 1000
    chunk_overlap: int = 200
    similarity_top_k: int = 5
    reranker_enabled: bool = True

    # Authentication
    # Development defaults only; override through EAI_ variables in production.
    # Plain env vars (DATABASE_URL, QDRANT_HOST, QDRANT_PORT, SECRET_KEY,
    # ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_DAYS) are also
    # accepted from .env or OS environment so Docker Compose service env vars work
    # without requiring the EAI_ prefix for non-admin settings.
    admin_email: str = Field(
        "admin@enterprisegenai.com",
        validation_alias="EAI_ADMIN_EMAIL",
    )
    admin_password: str = Field(
        "admin123",
        validation_alias="EAI_ADMIN_PASSWORD",
    )

    # Monitoring
    enable_metrics: bool = True

    # File upload
    max_upload_size: int = 10 * 1024 * 1024  # 10MB
    allowed_extensions: list[str] = ["pdf", "docx", "txt", "csv"]
    pdf_batch_size: int = Field(
        5,
        validation_alias=AliasChoices("PDF_BATCH_SIZE", "EAI_PDF_BATCH_SIZE"),
    )
    vite_api_url: str = Field(
        "http://localhost:8000/api/v1",
        validation_alias=AliasChoices("VITE_API_URL", "EAI_VITE_API_URL"),
    )


# Global settings instance - created lazily when first accessed
_settings_instance: Settings | None = None


def get_settings() -> Settings:
    """Return the global Settings instance, lazily initializing it."""
    global _settings_instance
    if _settings_instance is None:
        _settings_instance = Settings()
    return _settings_instance


# Module-level settings instance
settings = get_settings()


def _normalize_credential(value: str) -> str:
    """Normalize a credential value by stripping whitespace and lowercasing."""
    return value.strip().lower()


def check_production_credentials() -> None:
    """Reject known unsafe default admin credentials outside debug mode."""

    from app.core.config import get_settings
    settings = get_settings()

    if not settings.debug:
        normalized_email = _normalize_credential(settings.admin_email)
        normalized_password = _normalize_credential(settings.admin_password)

        if not normalized_email or not normalized_password:
            raise RuntimeError(
                "Production credentials cannot be blank or whitespace-only. "
                "Set EAI_ADMIN_EMAIL and EAI_ADMIN_PASSWORD via environment variable."
            )

        unsafe_emails = {
            "admin@enterprisegenai.com",
            "admin@example.com",
        }
        unsafe_passwords = {
            "admin123",
            "password",
            "default",
            "change-me",
        }

        if normalized_email in unsafe_emails:
            raise RuntimeError(
                "Production credential is using a known default email. "
                "Set EAI_ADMIN_EMAIL via environment variable in production."
            )

        if normalized_password in unsafe_passwords:
            raise RuntimeError(
                "Production credential is using a known default password. "
                "Set EAI_ADMIN_PASSWORD via environment variable in production."
            )