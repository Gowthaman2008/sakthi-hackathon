"""Application configuration loaded from environment variables (local + Vercel/Neon)."""
import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parent.parent.parent


def _normalize_db_url(raw: str) -> str:
    url = raw.strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://") and not url.startswith("postgresql+"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = ""
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    app_host: str = "127.0.0.1"
    app_port: int = 3000
    max_upload_mb: int = 4  # Safe within Vercel 4.5 MB serverless request payload limit
    max_import_rows: int = 20000
    data_dir: Path = ROOT_DIR / "data"
    models_dir: Path = ROOT_DIR / "models"
    frontend_dist_dir: Path = ROOT_DIR / "frontend" / "dist"

    @property
    def effective_database_url(self) -> str:
        raw = (
            self.database_url
            or os.environ.get("DATABASE_URL")
            or os.environ.get("POSTGRES_URL")
            or os.environ.get("NEON_DATABASE_URL")
            or ""
        )
        if raw:
            return _normalize_db_url(raw)
        if self.is_vercel:
            # Avoid read-only /var/task/zerodefect.db crash if DATABASE_URL is not yet configured
            return "sqlite:////tmp/zerodefect_fallback.db"
        return f"sqlite:///{(ROOT_DIR / 'zerodefect.db').as_posix()}"

    @property
    def has_configured_postgres(self) -> bool:
        raw = (
            self.database_url
            or os.environ.get("DATABASE_URL")
            or os.environ.get("POSTGRES_URL")
            or os.environ.get("NEON_DATABASE_URL")
            or ""
        )
        return bool(raw and not raw.startswith("sqlite"))

    @property
    def is_vercel(self) -> bool:
        return os.environ.get("VERCEL") == "1"

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        vercel_url = os.environ.get("VERCEL_URL")
        if vercel_url:
            origins.append(f"https://{vercel_url}")
        return origins


settings = Settings()
