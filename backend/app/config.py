from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
ROOT_DIR = BASE_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    app_name: str = "HireWise AI"
    app_env: str = "development"
    api_prefix: str = "/api/v1"

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_fast_model: str = "llama-3.1-8b-instant"

    mongodb_uri: str = ""
    mongodb_db: str = "talentlens"

    chroma_dir: str = str(BASE_DIR / "data" / "chroma")
    embedding_backend: str = "auto"  # auto | minilm | hash

    cors_origins: str = "http://127.0.0.1:5500,http://localhost:5500"
    max_upload_mb: int = 10
    screening_concurrency: int = 2

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


def validate_settings(settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    if settings.app_env.lower() == "production":
        if not settings.mongodb_uri:
            raise RuntimeError("MONGODB_URI is required in production; in-memory storage is not persistent")
        if "*" in settings.cors_list:
            raise RuntimeError("CORS_ORIGINS must not contain '*' in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()
