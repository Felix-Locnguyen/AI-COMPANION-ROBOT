from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ModelUnavailableError, NotFoundError
from app.models import AiModel, AiProvider, Conversation
from app.schemas.model import ModelOut, SettingsOut
from app.services.providers import factory


def list_available(db: Session) -> list[ModelOut]:
    """Model chat, đang bật, của provider đã cấu hình — đặc tả §3.4."""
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
    return [
        ModelOut(id=model.id, name=model.name, provider=provider.name)
        for model, provider in rows
        if factory.is_configured(provider.name)
    ]


def get_settings(db: Session, conversation_id: int) -> SettingsOut:
    conversation = _conversation(db, conversation_id)
    return SettingsOut(conversation_id=conversation.id,
                       model_id=conversation.settings.model_id)


def set_model(db: Session, conversation_id: int, model_id: int) -> SettingsOut:
    conversation = _conversation(db, conversation_id)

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
    if model is None or not factory.is_configured(model.provider.name):
        raise ModelUnavailableError(f"Model {model_id} không khả dụng")

    result = SettingsOut(conversation_id=conversation.id, model_id=model.id)
    conversation.settings.model_id = model.id
    db.commit()
    return result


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
