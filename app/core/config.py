import re
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Learnova API"
    environment: str = "local"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./learnova.db"
    db_schema: str = "learnova"
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800

    jwt_secret_key: str = "unsafe-development-secret-change-me-please"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    cors_origins: str = "http://localhost:3000"

    ai_base_url: str = "https://api.openai.com/v1"
    ai_api_key: str = ""
    ai_model: str = ""

    # Private S3 storage (uses EC2 IAM Instance Role by default)
    s3_bucket_name: str = ""
    s3_region: str = "ap-south-1"
    s3_documents_prefix: str = "documents"
    s3_presigned_expire_seconds: int = 300
    max_upload_bytes: int = 10 * 1024 * 1024

    # AI Video Studio providers & cost controls (never expose keys to frontend)
    video_tts_provider: str = "azure_speech"
    azure_speech_key: str = ""
    azure_speech_region: str = "centralindia"
    elevenlabs_api_key: str = ""
    video_avatar_provider: str = "heygen"
    heygen_api_key: str = ""
    video_monthly_budget_inr: float = 3000.0
    video_max_avatar_seconds_per_lesson: int = 90
    video_work_dir: str = "/tmp/learnova-video-studio"
    video_s3_prefix: str = "video-studio"
    usd_to_inr_rate: float = 85.0

    @field_validator("db_schema")
    @classmethod
    def validate_db_schema(cls, value: str):
        if value and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
            raise ValueError("DB_SCHEMA must be a valid SQL identifier")
        return value

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_secret_in_non_local(cls, value: str, info):
        environment = info.data.get("environment", "local")
        if environment != "local" and len(value) < 32:
            raise ValueError(
                "JWT_SECRET_KEY must be at least 32 characters outside local development"
            )
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
