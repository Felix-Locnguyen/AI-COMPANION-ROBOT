"""WP-09 — trigger/scheduler: daily schedule → enqueue job (không chạy trùng).

- next_daily_run: lần kế tiếp lúc hour:minute GIỜ LOCAL (AC đúng múi giờ).
- claim_due: nhận trigger đến hạn (FOR UPDATE SKIP LOCKED) và TÍNH next_at TRƯỚC
  khi trả về → 2 lần tick không bao giờ fire cùng 1 lần (AC không chạy trùng);
  enqueue kèm idempotency_key theo fire-time (chống duplicate khi restart).
"""
import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Trigger
from app.services.jobs import outbox

logger = logging.getLogger("app.triggers")


def next_daily_run(hour: int, minute: int, now: datetime | None = None) -> datetime:
    now = now or datetime.now().astimezone()
    cand = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if cand <= now:
        cand += timedelta(days=1)
    return cand


def create_schedule(db: Session, user_id: int, name: str,
                    hour: int, minute: int) -> Trigger:
    trig = Trigger(
        user_id=user_id, kind="schedule", name=name,
        spec={"hour": hour, "minute": minute},
        enabled=True, next_at=next_daily_run(hour, minute),
    )
    db.add(trig)
    db.commit()
    db.refresh(trig)
    return trig


def claim_due(db: Session) -> list[Trigger]:
    """Nhận trigger enabled đến hạn + đẩy next_at lên lần kế tiếp (nguyên tử)."""
    now = datetime.now().astimezone()
    rows = db.scalars(
        select(Trigger)
        .where(Trigger.enabled.is_(True), Trigger.next_at <= now)
        .with_for_update(skip_locked=True)
    ).all()
    for t in rows:
        hour = int((t.spec or {}).get("hour", 8))
        minute = int((t.spec or {}).get("minute", 0))
        t.last_run_at = t.next_at
        t.next_at = next_daily_run(hour, minute, now)
    if rows:
        db.commit()
    return rows


def tick(db: Session) -> int:
    """1 vòng scheduler: trigger đến hạn → enqueue job. Trả về số job đã tạo."""
    fired = claim_due(db)
    for t in fired:
        fire_key = f"trigger-{t.id}-{(t.last_run_at or t.next_at).isoformat()}"
        outbox.enqueue(
            db, "trigger_run",
            {"trigger_id": t.id, "name": t.name, "text": t.name},
            idempotency_key=fire_key, max_attempts=1,
        )
        logger.info("trigger #%s '%s' → job (fire_key=%s)", t.id, t.name, fire_key)
    return len(fired)


async def _loop(tick_s: float) -> None:
    from app.db.session import SessionLocal
    logger.info("trigger scheduler started (tick=%.0fs)", tick_s)
    while True:
        db = SessionLocal()
        try:
            n = await asyncio.to_thread(tick, db)   # thao tác DB sync → thread
            if n:
                logger.info("trigger tick: %d job(s)", n)
        except Exception as e:
            logger.error("trigger tick lỗi: %s", e)
        finally:
            db.close()
        await asyncio.sleep(tick_s)


def start_scheduler() -> asyncio.Task:
    from app.core.config import get_settings
    return asyncio.create_task(_loop(get_settings().trigger_tick_seconds))


async def stop_scheduler(task: asyncio.Task) -> None:
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    logger.info("trigger scheduler stopped")
