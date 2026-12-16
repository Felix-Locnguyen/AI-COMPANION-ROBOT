"""Outbox jobs: enqueue / claim (SKIP LOCKED) / chuyển trạng thái / hồi phục.

Mọi thao tác sync Session (như phần còn lại của codebase). Claim dùng
`FOR UPDATE SKIP LOCKED` — 2 worker song song không bao giờ nhận cùng 1 job (AC).
"""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.job import Job

logger = logging.getLogger("app.jobs")

# Giây — job 'claimed'/'running' quá hạn (worker chết giữa chừng) bị hồi phục
STALE_CLAIM_SECONDS = 120
RETRY_BACKOFF_SECONDS = 10


def _now() -> datetime:
    return datetime.now(timezone.utc)


def enqueue(
    db: Session,
    kind: str,
    payload: dict | None = None,
    *,
    idempotency_key: str | None = None,
    run_at: datetime | None = None,
    max_attempts: int = 3,
) -> tuple[Job, bool]:
    """Tạo job. Trả về (job, created=False) nếu idempotency_key đã tồn tại."""
    if idempotency_key:
        existing = db.scalar(select(Job).where(Job.idempotency_key == idempotency_key))
        if existing is not None:
            return existing, False
    job = Job(
        kind=kind,
        payload=payload,
        idempotency_key=idempotency_key,
        max_attempts=max_attempts,
        next_at=run_at or _now(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job, True


def claim_next(db: Session) -> Job | None:
    """Nhận 1 job pending đến hạn — an toàn với nhiều worker (SKIP LOCKED)."""
    job = db.scalar(
        select(Job)
        .where(Job.status == "pending", Job.next_at <= _now())
        .order_by(Job.id)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if job is None:
        return None
    job.status = "claimed"
    job.claimed_at = _now()
    db.commit()
    db.refresh(job)
    return job


def mark_running(db: Session, job: Job) -> None:
    job.status = "running"
    job.started_at = _now()
    db.commit()


def mark_progress(db: Session, job: Job, progress: int) -> None:
    job.progress = max(0, min(100, progress))
    db.commit()


def mark_succeeded(db: Session, job: Job, result: dict | None = None) -> None:
    job.status = "succeeded"
    job.result = result
    job.progress = 100
    job.error = None
    job.finished_at = _now()
    db.commit()


def mark_failed(db: Session, job: Job, error: str) -> None:
    """Thử lại nếu còn lượt (attempts < max) — nếu không → dead (bỏ)."""
    job.attempts += 1
    job.error = error[:2000]
    if job.attempts >= job.max_attempts:
        job.status = "dead"
        job.finished_at = _now()
    else:
        job.status = "pending"                     # quay lại hàng đợi
        job.next_at = _now() + timedelta(seconds=RETRY_BACKOFF_SECONDS)
        job.claimed_at = None
        job.started_at = None
    db.commit()


def recover_stale(db: Session) -> int:
    """Job claimed/running quá hạn (worker chết) → về pending (AC hồi phục).

    Trạng thái 'uncertain' (đã gửi ra ngoài) chỉ dành cho WP-07 — ở đây mọi
    job chưa có cờ 'externally_sent' đều an toàn để chạy lại.
    """
    cutoff = _now() - timedelta(seconds=STALE_CLAIM_SECONDS)
    rows = db.scalars(
        select(Job)
        .where(Job.status.in_(("claimed", "running")), Job.claimed_at < cutoff)
        .with_for_update(skip_locked=True)
    ).all()
    for job in rows:
        job.status = "pending"
        job.claimed_at = None
        job.started_at = None
        job.next_at = _now()
        logger.warning("hồi phục job #%s (%s) về pending — claimed quá hạn", job.id, job.kind)
    db.commit()
    return len(rows)
