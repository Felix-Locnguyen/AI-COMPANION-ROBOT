from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Đọc .env. Thiếu DATABASE_URL thì lỗi ngay khi khởi tạo (dừng app)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str                       # bắt buộc
    gemini_api_key: str | None = None       # thiếu key → provider đó không dùng được
    openai_api_key: str | None = None
    ollama_base_url: str = "http://localhost:11434"
    default_provider: str = "gemini"
    default_model: str = "gemini-3-flash-preview"
    cors_origins: str = "http://localhost:5173"
    ai_timeout_seconds: float = 30.0

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
