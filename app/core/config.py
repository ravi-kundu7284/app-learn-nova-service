from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Learnova API"
    environment: str = "local"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./learnova.db"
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

    # Private S3 document storage (uses EC2 IAM instance role by default)
    s3_bucket_name: str = ""
    s3_region: str = "ap-south-1"
    s3_documents_prefix: str = "documents"
    s3_presigned_expire_seconds: int = 300
    max_upload_bytes: int = 10 * 1024 * 1024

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
