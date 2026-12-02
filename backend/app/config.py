from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Runtime configuration. All values can be overridden by environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "VeriAI"
    environment: str = "development"
    api_prefix: str = "/api/v1"

    secret_key: str = "dev-insecure-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 7

    database_url: str = f"sqlite+pysqlite:///{(PROJECT_ROOT / 'database' / 'veriai.db').as_posix()}"
    auto_create_tables: bool = True

    storage_root: Path = PROJECT_ROOT / "storage"
    datasets_dir: Path = PROJECT_ROOT / "datasets"
    max_upload_mb: int = 25
    allowed_mime: str = "application/pdf,image/png,image/jpeg"

    pipeline_workers: int = 2
    pipeline_sync: bool = False

    rate_limit_per_minute: int = 240
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"

    @property
    def allowed_mime_list(self) -> list[str]:
        return [m.strip() for m in self.allowed_mime.split(",") if m.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def uploads_dir(self) -> Path:
        return self.storage_root / "uploads"

    @property
    def processed_dir(self) -> Path:
        return self.storage_root / "processed"

    @property
    def reports_dir(self) -> Path:
        return self.storage_root / "reports"

    def ensure_dirs(self) -> None:
        for path in (self.uploads_dir, self.processed_dir, self.reports_dir):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
