import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.db.seed import get_default_user
from app.db.session import SessionLocal, get_db
from app.schemas.chat import ChatRequest, ChatResponse
from app.services import chat_service

router = APIRouter()


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, db: Session = Depends(get_db)):
    user = get_default_user(db)
    try:
        return await chat_service.send_message(db, request, user)
    except ValueError as e:          # message rỗng/quá dài từ clean_message()
        raise HTTPException(status_code=422, detail=str(e))
    # NotFoundError → handler 404 đã đăng ký ở main.py


def _ndjson(event: dict) -> str:
    """Mỗi event một dòng JSON; done mang data ChatResponse đầy đủ."""
    if event["type"] == "done":
        event = {"type": "done", "data": event["data"].model_dump()}
    return json.dumps(event, ensure_ascii=False) + "\n"


@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    """Streaming NDJSON (S4): delta* → done. Session do endpoint tự quản lý —
    FastAPI đóng Depends(get_db) TRƯỚC khi body stream được gửi."""
    db = SessionLocal()
    try:
        user = get_default_user(db)
        prepared = await chat_service.prepare(db, request, user)   # 422/404 ở đây
    except ValueError as e:
        db.close()
        raise HTTPException(status_code=422, detail=str(e))
    except Exception:
        db.close()
        raise                       # NotFoundError → handler 404 ở main.py

    async def _iter():
        try:
            async for event in chat_service.send_message_stream(db, prepared):
                yield _ndjson(event)
        finally:
            db.close()

    return StreamingResponse(_iter(), media_type="application/x-ndjson")
