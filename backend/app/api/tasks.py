"""WP-05 — task/job API: tạo job bền + truy vấn trạng thái."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Job
from app.schemas.task import TaskCreate, TaskOut
from app.services.jobs import outbox
from app.services.jobs.worker import known_kinds

router = APIRouter()


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(body: TaskCreate, db: Session = Depends(get_db)):
    """Tạo job. idempotency_key trùng → trả job cũ. kind chưa có handler → 422."""
    if body.kind not in known_kinds():
        raise HTTPException(
            status_code=422,
            detail=f"kind '{body.kind}' chưa có handler — đang có: {', '.join(known_kinds())}",
        )
    job, _created = outbox.enqueue(
        db, body.kind, body.payload, idempotency_key=body.idempotency_key
    )
    return job


@router.get("/tasks/{job_id}", response_model=TaskOut)
def get_task(job_id: int, db: Session = Depends(get_db)):
    job = db.scalar(select(Job).where(Job.id == job_id))
    if job is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy job {job_id}")
    return job
