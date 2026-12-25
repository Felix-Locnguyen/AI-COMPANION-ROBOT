from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.model import ModelOut, SettingsOut, SettingsUpdate
from app.services import model_service

router = APIRouter()


@router.get("/models", response_model=list[ModelOut])
def list_models(db: Session = Depends(get_db)):
    return model_service.list_available(db)


@router.patch("/conversations/{conversation_id}/settings", response_model=SettingsOut)
def patch_settings(conversation_id: str, body: SettingsUpdate, db: Session = Depends(get_db)):
    # conv id từ bridge là hex (uuid[:12]) — FastAPI int sẽ 422; số thì ép int cho response
    conv = int(conversation_id) if conversation_id.isdigit() else conversation_id
    return model_service.set_model(db, conv, body.model_id)
