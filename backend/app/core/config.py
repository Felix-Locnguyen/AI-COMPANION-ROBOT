from functools import lru_cache

from cryptography.fernet import Fernet
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Đọc .env. Thiếu DATABASE_URL thì lỗi ngay khi khởi tạo (dừng app)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str                       # bắt buộc
    encryption_key: str                     # Fernet — mã hóa API key (bắt buộc)
    gemini_api_key: str | None = None       # thiếu key → provider đó không dùng được
    openai_api_key: str | None = None
    ollama_base_url: str = "http://localhost:11434"
    default_provider: str = "ollama"             # Qwen local — không phụ thuộc key ngoài
    default_model: str = "qwen3:8b"
    cors_origins: str = "http://localhost:5173"
    ai_timeout_seconds: float = 30.0
    ai_total_timeout_seconds: float = 60.0   # trần TỔNG 1 lượt chat (chờ AI + tool)

    # Giọng nói (AI Cube — Pha 1, §4: cấu hình nằm trong .env)
    silence_timeout_ms: int = 1500        # tự dừng ghi sau ~1.5s im lặng
    stt_model_size: str = "small"         # faster-whisper: tiny/base/small/medium...
    stt_language: str = "vi"
    stt_min_avg_logprob: float = -1.5     # thấp hơn → tín hiệu không rõ, mời nói lại
    stt_max_bytes: int = 5 * 1024 * 1024  # giới hạn upload âm thanh
    tts_engine: str = "edge"              # edge | piper (piper chưa cài)
    tts_voice: str = "vi-VN-HoaiMyNeural"  # NamMinh từng bị service chặn (1006) — đã đổi
    tts_max_chars: int = 600              # dài hơn thì đọc tóm tắt
    tts_timeout_seconds: float = 15.0     # trần mỗi lần thử edge-tts (1 chunk)

    # Web access (AI Cube Pha 2 — §2)
    searxng_base_url: str = "http://localhost:8888"   # SearXNG Docker, JSON bật
    web_search_timeout: float = 8.0       # không được treo app khi SearXNG chậm (§2)
    web_fetch_timeout: float = 10.0
    web_fetch_max_chars: int = 8000       # giới hạn nội dung fetch_page

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @field_validator("encryption_key")
    @classmethod
    def _encryption_key_hop_le(cls, v: str) -> str:
        """Sai format Fernet → dừng app ngay khi khởi tạo (fail-fast)."""
        Fernet(v.encode())                  # sai → ValueError → pydantic báo lỗi rõ
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
