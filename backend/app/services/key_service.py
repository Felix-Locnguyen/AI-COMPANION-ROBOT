from sqlalchemy import and_, delete, select
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import get_settings
from app.core.errors import NotFoundError
from app.models import AiProvider, User, UserApiKey
from app.schemas.provider import ProviderOut

DISPLAY_NAMES = {
    "ollama": "Qwen (Ollama local)",
    "openai": "ChatGPT (OpenAI)",
    "anthropic": "Claude (Anthropic)",
    "gemini": "Gemini (Google)",
    "deepseek": "DeepSeek",
    "mimo": "MiMo (Xiaomi)",
    "groq": "Groq",
    "xai": "Grok (xAI)",
}


def resolve_key(db: Session, user: User, provider_name: str) -> str | None:
    """Key từ DB (ưu tiên) hoặc .env (fallback). Ollama không cần key → None.
    Giải mã lỗi → ném KeyCryptoError (người gọi tự xử lý)."""
    provider = db.scalar(select(AiProvider).where(AiProvider.name == provider_name))
    if provider is None:
        return None
    row = db.scalar(
        select(UserApiKey).where(
            UserApiKey.user_id == user.id,
            UserApiKey.provider_id == provider.id,
        )
    )
    if row is not None:
        return crypto.decrypt(row.encrypted_key)

    settings = get_settings()
    if provider_name == "gemini":
        return settings.gemini_api_key
    if provider_name == "openai":
        return settings.openai_api_key
    return None


def list_providers(db: Session, user: User) -> list[ProviderOut]:
    settings = get_settings()
    rows = db.execute(
        select(AiProvider, UserApiKey)
        .outerjoin(
            UserApiKey,
            and_(UserApiKey.provider_id == AiProvider.id,
                 UserApiKey.user_id == user.id),
        )
        .order_by(AiProvider.id)
    ).all()
    return [_to_out(settings, provider, key_row) for provider, key_row in rows]


def save_key(db: Session, user: User, provider_name: str, api_key: str) -> ProviderOut:
    provider = _get_provider(db, provider_name)
    row = db.scalar(
        select(UserApiKey).where(
            UserApiKey.user_id == user.id,
            UserApiKey.provider_id == provider.id,
        )
    )
    if row is None:
        row = UserApiKey(user_id=user.id, provider_id=provider.id)
        db.add(row)
    row.encrypted_key = crypto.encrypt(api_key)   # chỉ bytes mã hóa mới vào DB
    row.key_last4 = api_key[-4:]
    db.commit()
    return _to_out(get_settings(), provider, row)


def delete_key(db: Session, user: User, provider_name: str) -> None:
    provider = _get_provider(db, provider_name)
    result = db.execute(
        delete(UserApiKey).where(
            UserApiKey.user_id == user.id,
            UserApiKey.provider_id == provider.id,
        )
    )
    if result.rowcount == 0:
        raise NotFoundError(f"Chưa có API key cho {provider_name}")
    db.commit()


def _get_provider(db: Session, name: str) -> AiProvider:
    provider = db.scalar(select(AiProvider).where(AiProvider.name == name))
    if provider is None:
        raise NotFoundError(f"Không tìm thấy nhà cung cấp {name}")
    return provider


def _to_out(settings, provider: AiProvider, key_row: UserApiKey | None) -> ProviderOut:
    return ProviderOut(
        name=provider.name,
        display_name=DISPLAY_NAMES.get(provider.name, provider.name),
        configured=_configured(provider.name, key_row is not None, settings),
        key_mask=_mask(key_row),
        is_default=provider.name == settings.default_provider,
    )


def _configured(name: str, has_db_key: bool, settings) -> bool:
    if name == "ollama":
        return bool(settings.ollama_base_url)        # không cần key
    if has_db_key:
        return True
    if name == "gemini":
        return bool(settings.gemini_api_key)
    if name == "openai":
        return bool(settings.openai_api_key)
    return False                                      # các hãng khác: phải có key DB


def _mask(row: UserApiKey | None) -> str | None:
    if row is None:
        return None
    return f"••••{row.key_last4}" if row.key_last4 else "••••"
