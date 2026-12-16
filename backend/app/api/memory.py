"""WP-08 — memory API: xem + xóa ghi nhớ người dùng."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.seed import get_default_user
from app.db.session import get_db
from app.schemas.memory import MemoryOut
from app.services.memory import store

router = APIRouter()


@router.get("/memory", response_model=list[MemoryOut])
def list_memory(kind: str | None = None, db: Session = Depends(get_db)):
    user = get_default_user(db)
    return store.list_memories(db, user.id, kind=kind)


@router.delete("/memory/{memory_id}", status_code=204)
def delete_memory(memory_id: int, db: Session = Depends(get_db)):
    user = get_default_user(db)
    if not store.delete_memory(db, user.id, memory_id):
        raise HTTPException(status_code=404, detail=f"Không tìm thấy memory {memory_id}")
