"""WP-05/07 — task/job API: tạo job bền + truy vấn trạng thái.

WP-07: ẩn toàn bộ khi mika_enabled=false (AC — như Mika ẩn tool khi chưa cấu hình).
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models import Job
from app.schemas.task import TaskCreate, TaskOut
from app.services.jobs import outbox
from app.services.jobs.worker import known_kinds

router = APIRouter()


def _require_enabled():
    if not get_settings().mika_enabled:
        raise HTTPException(status_code=404, detail="Tính năng tasks đã tắt (mika_enabled=false)")


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(body: TaskCreate, db: Session = Depends(get_db)):
    """Tạo job. idempotency_key trùng → trả job cũ. kind chưa có handler → 422."""
    _require_enabled()
    if body.kind not in known_kinds():
        raise HTTPException(
            status_code=422,
            detail=f"kind '{body.kind}' chưa có handler — đang có: {', '.join(known_kinds())}",
        )
    # Task điện thoại không retry (tránh chạy lại goal đã half-done) — WP-07
    max_attempts = 1 if body.kind == "mika_run_task" else 3
    job, _created = outbox.enqueue(
        db, body.kind, body.payload,
        idempotency_key=body.idempotency_key, max_attempts=max_attempts,
    )
    return job


@router.get("/tasks/{job_id}", response_model=TaskOut)
def get_task(job_id: int, db: Session = Depends(get_db)):
    _require_enabled()
    job = db.scalar(select(Job).where(Job.id == job_id))
    if job is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy job {job_id}")
    return job
