import json

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.db.seed import get_default_user
from app.db.session import get_db
from app.models import Message, MessageFeedback
from app.schemas.feedback import FeedbackIn, FeedbackOut

router = APIRouter()


@router.post("/messages/{message_id}/feedback", response_model=FeedbackOut)
def create_feedback(message_id: int, body: FeedbackIn, db: Session = Depends(get_db)):
    """Tạo hoặc cập nhật đánh giá — chỉ cho tin assistant."""
    user = get_default_user(db)
    message = db.scalar(select(Message).where(Message.id == message_id))
    if message is None or message.role != "assistant":
        raise NotFoundError(f"Không tìm thấy tin nhắn assistant {message_id}")

    feedback = db.scalar(
        select(MessageFeedback).where(
            MessageFeedback.message_id == message_id,
            MessageFeedback.user_id == user.id,
        )
    )
    if feedback is None:
        feedback = MessageFeedback(message_id=message_id, user_id=user.id)
        db.add(feedback)
    feedback.rating = body.rating
    feedback.corrected_reply = body.corrected_reply
    feedback.note = body.note
    db.commit()

    return FeedbackOut(
        message_id=message_id,
        rating=feedback.rating,
        corrected_reply=feedback.corrected_reply,
        note=feedback.note,
    )


@router.get("/training/export")
def export_training(db: Session = Depends(get_db)):
    """JSONL {message_id, input, output} — đã chốt: xuất tất cả cặp AI đã trả lời;
    bỏ câu fallback, bỏ -1 chưa sửa, ưu tiên corrected_reply."""
    user = get_default_user(db)

    feedbacks = {
        f.message_id: f
        for f in db.scalars(
            select(MessageFeedback).where(MessageFeedback.user_id == user.id)
        )
    }
    messages = db.scalars(
        select(Message).order_by(Message.conversation_id, Message.id)
    ).all()

    lines = []
    last_user: dict[int, str] = {}
    for message in messages:
        if message.role == "user":
            last_user[message.conversation_id] = message.content
            continue
        if message.role != "assistant" or message.source != "ai":
            continue                      # fallback → bỏ
        feedback = feedbacks.get(message.id)
        if feedback is not None and feedback.rating == -1 and not feedback.corrected_reply:
            continue                      # -1 chưa sửa → bỏ
        input_text = last_user.get(message.conversation_id)
        if input_text is None:
            continue                      # không có tin user trước đó → bỏ
        output = (feedback.corrected_reply
                  if feedback and feedback.corrected_reply
                  else message.content)
        lines.append(json.dumps(
            {"message_id": message.id, "input": input_text, "output": output},
            ensure_ascii=False,
        ))

    content = "\n".join(lines) + ("\n" if lines else "")
    return Response(content=content, media_type="application/x-ldjson; charset=utf-8")
