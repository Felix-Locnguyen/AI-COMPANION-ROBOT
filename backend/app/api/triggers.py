"""WP-09 — trigger API: tạo/xem/xóa lịch nhắc (schedule daily, giờ local)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.seed import get_default_user
from app.db.session import get_db
from app.schemas.trigger import TriggerCreate, TriggerOut
from app.models import Trigger
from app.services.triggers import scheduler

router = APIRouter()


@router.post("/triggers", response_model=TriggerOut, status_code=201)
def create_trigger(body: TriggerCreate, db: Session = Depends(get_db)):
    if body.kind != "schedule":
        raise HTTPException(status_code=422,
                            detail="MVP chỉ hỗ trợ kind='schedule' (daily)")
    user = get_default_user(db)
    return scheduler.create_schedule(db, user.id, body.name, body.hour, body.minute)


@router.get("/triggers", response_model=list[TriggerOut])
def list_triggers(db: Session = Depends(get_db)):
    user = get_default_user(db)
    return list(db.scalars(
        select(Trigger).where(Trigger.user_id == user.id).order_by(Trigger.id)
    ).all())


@router.delete("/triggers/{trigger_id}", status_code=204)
def delete_trigger(trigger_id: int, db: Session = Depends(get_db)):
    user = get_default_user(db)
    row = db.scalar(select(Trigger).where(
        Trigger.id == trigger_id, Trigger.user_id == user.id,
    ))
    if row is None:
        raise HTTPException(status_code=404,
                            detail=f"Không tìm thấy trigger {trigger_id}")
    db.delete(row)
    db.commit()
