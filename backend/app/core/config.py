"""Environment-based application configuration."""

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and optional .env."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "NexusOps"
    app_env: str = "development"
    app_version: str = "0.1.0"
    api_prefix: str = "/api/v1"
    log_level: str = "INFO"

    sqlite_db_path: str = "data/nexusops.db"

    github_token: Optional[str] = None
    github_api_base_url: str = "https://api.github.com"
    github_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    github_cache_ttl_seconds: int = Field(default=300, ge=0, le=86400)

    alibaba_raw_dir: str = "data/alibaba_2021"
    alibaba_processed_dir: str = "data/processed"

    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-2.5-flash"

    @property
    def resolved_db_path(self) -> Path:
        """Resolve relative SQLite paths against the repository root."""
        path = Path(self.sqlite_db_path)
        if path.is_absolute():
            return path
        return PROJECT_ROOT / path

    @property
    def resolved_alibaba_raw_dir(self) -> Path:
        path = Path(self.alibaba_raw_dir)
        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def resolved_alibaba_processed_dir(self) -> Path:
        path = Path(self.alibaba_processed_dir)
        return path if path.is_absolute() else PROJECT_ROOT / path


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
