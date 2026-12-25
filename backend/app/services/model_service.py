from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import KeyCryptoError
from app.core.errors import ModelUnavailableError, NotFoundError
from app.db.seed import get_default_user
from app.models import AiModel, AiProvider, Conversation, User
from app.schemas.model import ModelOut, SettingsOut
from app.services import key_service
from app.services.providers import factory


def list_available(db: Session) -> list[ModelOut]:
    """Model chat, đang bật, của provider đã cấu hình (key DB + .env) — đặc tả §3.4."""
    rows = db.execute(
        select(AiModel, AiProvider)
        .join(AiProvider, AiModel.provider_id == AiProvider.id)
        .where(
            AiModel.type == "chat",
            AiModel.is_active.is_(True),
            AiProvider.is_active.is_(True),
        )
        .order_by(AiModel.id)
    ).all()

    user = get_default_user(db)
    keys: dict[str, str | None] = {}

    def configured(name: str) -> bool:
        if name not in keys:
            keys[name] = _key_or_none(db, user, name)
        return factory.is_configured(name, keys[name])

    return [
        ModelOut(id=model.id, name=model.name, provider=provider.name)
        for model, provider in rows
        if configured(provider.name)
    ]


def get_settings(db: Session, conversation_id: int) -> SettingsOut:
    conversation = _conversation(db, conversation_id)
    return SettingsOut(conversation_id=conversation.id,
                       model_id=conversation.settings.model_id)


def set_model(db: Session, conversation_id: int | str, model_id: int) -> SettingsOut:
    """Ghi não active TOÀN CỘC (users.active_model_id) — nguồn duy nhất cho gateway /v1.

    conversation_id trong route chỉ để tương thích URL; không tra conversation nữa
    (GĐ4.5 — web không có history per-conversation)."""
    model = db.scalar(
        select(AiModel)
        .join(AiProvider, AiModel.provider_id == AiProvider.id)
        .where(
            AiModel.id == model_id,
            AiModel.type == "chat",
            AiModel.is_active.is_(True),
            AiProvider.is_active.is_(True),
        )
    )
    # model không tồn tại / inactive / provider thiếu key → 400
    if model is None:
        raise ModelUnavailableError(f"Model {model_id} không khả dụng")
    user = get_default_user(db)
    if not factory.is_configured(model.provider.name,
                                 _key_or_none(db, user, model.provider.name)):
        raise ModelUnavailableError(f"Model {model_id} không khả dụng")

    user.active_model_id = model.id
    db.commit()
    return SettingsOut(conversation_id=conversation_id, model_id=model.id)


def _conversation(db: Session, conversation_id: int) -> Conversation:
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.deleted_at.is_(None),
        )
    )
    if conversation is None:
        raise NotFoundError(f"Không tìm thấy phiên chat {conversation_id}")
    return conversation


def _key_or_none(db: Session, user: User, name: str) -> str | None:
    """Key từ DB (.env fallback); key hỏng (giải mã lỗi) → coi như chưa cấu hình."""
    try:
        return key_service.resolve_key(db, user, name)
    except KeyCryptoError:
        return None
