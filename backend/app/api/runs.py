"""WP-02 — replay 1 lượt chat (dev-only): danh sách run_events theo seq."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import RunEvent
from app.schemas.run import RunEventOut

router = APIRouter()


@router.get("/runs/{run_id}/events", response_model=list[RunEventOut])
def run_events(run_id: str, db: Session = Depends(get_db)):
    """Dev-only: xem lại các sự kiện (meta/delta/tool_call/tool_result/error)
    của 1 lượt chat theo thứ tự seq. Trả [] nếu run_id chưa có gì."""
    rows = db.scalars(
        select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)
    ).all()
    return rows
