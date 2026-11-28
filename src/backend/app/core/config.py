from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://edumatch:edumatch@127.0.0.1:5432/edumatch"
    app_env: str = "development"
    jwt_secret: str = "development-only-change-me-at-least-32"
    service_api_key: str = "development-only-change-me-at-least-32"
    webhook_hmac_secret: str = "development-only-change-me-at-least-32"
    file_store_path: Path = Path("files")
    n8n_webhook_url: str = ""
    scoring_url: str = ""
    scoring_demo_school_id: str = ""
    # Fecha de negocio fija (demo con el dataset de enero 2026). Vacía = hoy en Guayaquil.
    business_date: date | None = None
    # Cobranza preventiva: nombre que firma los mensajes y portal al que remiten.
    school_display_name: str = "la institución"
    # Quién firma los avisos ("le saluda <contact_name>, de colecturía de <colegio>")
    contact_name: str = "el equipo financiero"
    portal_url: str = ""
    ocr_confidence_threshold: float = Field(default=0.85, ge=0, le=1)
    # Nitidez mínima de la foto (ver adapters/image_quality.py). Por debajo, va a revisión.
    # Nítidas: 0.25 o más; borrosas: 0.07 o menos (la 08 de la demo, 0.01). Con 0 se desactiva.
    ocr_min_sharpness: float = Field(default=0.12, ge=0, le=5)
    max_upload_bytes: int = Field(default=10_485_760, gt=0)
    jwt_minutes: int = 30
    auth_ip_per_minute: int = Field(default=30, gt=0)
    auth_global_per_minute: int = Field(default=120, gt=0)
    auth_account_failures: int = Field(default=5, gt=0)
    auth_pause_minutes: int = Field(default=15, gt=0)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""
    google_workspace_domain: str = ""
    staff_mfa_required: bool = False
    staff_mfa_encryption_key: str = ""
    cors_origins: str = "http://localhost:5173"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True
    # Si no está vacío, solo se envía a estos correos o dominios (`ana@x.ec,@colegio.ec`).
    # Sirve para la demo con un SMTP real: las familias del dataset tienen correos ficticios.
    smtp_allowed_recipients: str = ""
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-flash"
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_daily_budget_usd: Decimal = Decimal("1.00")

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.app_env == "production":
            if "*" in {origin.strip() for origin in self.cors_origins.split(",")}:
                raise ValueError("Configure orígenes explícitos para las sesiones web")
            for name in ("jwt_secret", "service_api_key", "webhook_hmac_secret"):
                value = getattr(self, name)
                if len(value) < 32 or value.startswith("development-only"):
                    raise ValueError(f"Configure {name} seguro para producción")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
