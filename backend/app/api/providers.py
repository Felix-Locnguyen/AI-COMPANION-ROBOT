from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.db.seed import get_default_user
from app.db.session import get_db
from app.schemas.provider import KeyIn, ProviderOut
from app.services import key_service

router = APIRouter()


@router.get("/providers", response_model=list[ProviderOut])
def list_providers(db: Session = Depends(get_db)):
    """Danh sách nhà cung cấp + trạng thái key (đã mask, không trả key thô)."""
    user = get_default_user(db)
    return key_service.list_providers(db, user)


@router.put("/providers/{provider_name}/key", response_model=ProviderOut)
def put_key(provider_name: str, body: KeyIn, db: Session = Depends(get_db)):
    """Lưu/cập nhật API key (mã hóa trước khi vào DB)."""
    user = get_default_user(db)
    return key_service.save_key(db, user, provider_name, body.api_key)


@router.delete("/providers/{provider_name}/key", status_code=204)
def delete_key(provider_name: str, db: Session = Depends(get_db)):
    """Xóa API key của provider."""
    user = get_default_user(db)
    key_service.delete_key(db, user, provider_name)
    return Response(status_code=204)
