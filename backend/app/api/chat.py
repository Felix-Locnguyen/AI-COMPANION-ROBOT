from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.seed import get_default_user
from app.db.session import get_db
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
