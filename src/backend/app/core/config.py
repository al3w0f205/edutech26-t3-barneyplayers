from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://edumatch:edumatch@127.0.0.1:5432/edumatch"
    app_env: str = "development"
    jwt_secret: str = "development-only-change-me"
    service_api_key: str = "development-only-change-me"
    webhook_hmac_secret: str = "development-only-change-me"
    file_store_path: Path = Path("files")
    n8n_webhook_url: str = ""
    ocr_confidence_threshold: float = Field(default=0.85, ge=0, le=1)
    max_upload_bytes: int = Field(default=10_485_760, gt=0)
    jwt_minutes: int = 30
    cors_origins: str = "http://localhost:5173"


@lru_cache
def get_settings() -> Settings:
    return Settings()
