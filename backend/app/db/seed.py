"""Thêm dữ liệu mặc định. Chạy lại bao nhiêu lần cũng không trùng:
python -m app.db.seed
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import AiModel, AiProvider, User

DEFAULT_USER_EMAIL = "default@cube-bot.local"
DISABLED_PASSWORD_HASH = "!disabled"   # giá trị vô hiệu — không đăng nhập được

DEFAULT_PROVIDERS = [
    "gemini", "openai", "ollama",
    "anthropic", "deepseek", "groq", "xai", "mimo",
]
DEFAULT_MODELS = {
    "gemini": "gemini-3.5-flash",         # verified qua models.list 12/2026 (cũ: gemini-3-flash-preview đã 404)
    "openai": "gpt-4o-mini",
    "ollama": "qwen3:8b",                 # Qwen local — mặc định (llama3.1 chưa từng pull)
    "anthropic": "claude-sonnet-5-5",
    "deepseek": "deepseek-chat",
    "groq": "openai/gpt-oss-120b",
    "xai": "grok-4.7",
    "mimo": "mimo-v2.5-pro",
}

# Tên model cũ đã bị Google gỡ (HTTP 404) — seed đổi tên idempotent cho DB đã chạy
_STALE_MODEL_NAMES = {"gemini": "gemini-3-flash-preview"}


def seed_all(db: Session) -> None:
    settings = get_settings()

    # 1. Người dùng mặc định (giai đoạn này chưa có đăng nhập)
    if db.scalar(select(User).where(User.email == DEFAULT_USER_EMAIL)) is None:
        db.add(User(email=DEFAULT_USER_EMAIL, password_hash=DISABLED_PASSWORD_HASH,
                    display_name="Cube-Bot"))

    # 2. Provider
    for name in DEFAULT_PROVIDERS:
        if db.scalar(select(AiProvider).where(AiProvider.name == name)) is None:
            db.add(AiProvider(
                name=name,
                base_url=settings.ollama_base_url if name == "ollama" else None,
            ))
    db.flush()

    # 3. Model tên cũ đã bị hãng gỡ (vd gemini-3-flash-preview → 404) — làm TRƯỚC
    #    để bước insert bên dưới thấy tên mới và không insert trùng.
    for provider_name, stale in _STALE_MODEL_NAMES.items():
        provider = db.scalar(select(AiProvider).where(AiProvider.name == provider_name))
        if provider is None:
            continue
        stale_row = db.scalar(
            select(AiModel).where(AiModel.provider_id == provider.id,
                                  AiModel.name == stale)
        )
        if stale_row is None:
            continue
        target = DEFAULT_MODELS[provider_name]
        target_exists = db.scalar(
            select(AiModel).where(AiModel.provider_id == provider.id,
                                  AiModel.name == target)
        )
        if target_exists is None:
            stale_row.name = target          # đổi tên tại chỗ
        else:
            stale_row.is_active = False      # đã có bản mới → tắt bản cũ
        db.flush()

    # 4. Model chat
    for name in DEFAULT_PROVIDERS:
        provider = db.scalar(select(AiProvider).where(AiProvider.name == name))
        # Provider mặc định (theo .env) dùng đúng DEFAULT_MODEL; hãng khác dùng DEFAULT_MODELS
        model_name = (settings.default_model if name == settings.default_provider
                      else DEFAULT_MODELS[name])
        exists = db.scalar(
            select(AiModel).where(AiModel.provider_id == provider.id,
                                  AiModel.name == model_name)
        )
        if exists is None:
            db.add(AiModel(provider_id=provider.id, name=model_name, type="chat"))

    # 5. Não mặc định cho default user — CHỈ khi chưa đặt (idempotent, không đè dropdown)
    user = db.scalar(select(User).where(User.email == DEFAULT_USER_EMAIL))
    if user is not None and user.active_model_id is None:
        provider = db.scalar(select(AiProvider).where(AiProvider.name == settings.default_provider))
        model = None
        if provider is not None:
            model = db.scalar(select(AiModel).where(
                AiModel.provider_id == provider.id,
                AiModel.name == settings.default_model))
        if model is not None:
            user.active_model_id = model.id

    db.commit()


def get_default_user(db: Session) -> User:
    user = db.scalar(select(User).where(User.email == DEFAULT_USER_EMAIL))
    if user is None:
        raise RuntimeError("Chưa seed người dùng mặc định — chạy: python -m app.db.seed")
    return user


if __name__ == "__main__":
    with SessionLocal() as db:
        seed_all(db)
        print("Seed xong.")
