from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.db.seed import get_default_user
from app.db.session import get_db
from app.models import Conversation, Message
from app.schemas.conversation import ConversationOut, MessageOut

router = APIRouter()


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(db: Session = Depends(get_db)):
    """Phiên của người dùng mặc định, chưa xóa, mới nhất trước."""
    user = get_default_user(db)
    return db.scalars(
        select(Conversation)
        .where(Conversation.user_id == user.id, Conversation.deleted_at.is_(None))
        .order_by(Conversation.id.desc())          # id tăng dần theo thời gian
    ).all()


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
def list_messages(conversation_id: int, db: Session = Depends(get_db)):
    user = get_default_user(db)
    conversation = _visible_conversation(db, conversation_id, user.id)
    return db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.id)                      # cũ → mới
    ).all()


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, db: Session = Depends(get_db)):
    user = get_default_user(db)
    conversation = _visible_conversation(db, conversation_id, user.id)
    conversation.deleted_at = func.now()           # xóa mềm — server clock
    db.commit()
    return Response(status_code=204)


def _visible_conversation(db: Session, conversation_id: int, user_id: int) -> Conversation:
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
            Conversation.deleted_at.is_(None),
        )
    )
    if conversation is None:
        raise NotFoundError(f"Không tìm thấy phiên chat {conversation_id}")
    return conversation