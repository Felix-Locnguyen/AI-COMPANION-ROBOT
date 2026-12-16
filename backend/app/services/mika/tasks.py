"""WP-07 — handler job `mika_run_task`: gọi REST Mika, poll đến khi xong.

Chạy trong jobs worker (đã có retry/idempotency từ WP-05). Tiến độ ghi vào
job.progress để GET /api/tasks/{id} xem được.
"""
import logging

from app.core.config import get_settings
from app.services.jobs import outbox
from app.services.mika.client import MikaError, get_client

logger = logging.getLogger("app.mika")


async def mika_run_task_handler(payload: dict, *, job=None, db=None) -> dict:
    client = get_client()
    if client is None:
        raise MikaError(
            "Chưa cấu hình Mika (MIKA_BASE_URL + MIKA_TOKEN) hoặc đã tắt mika_enabled"
        )
    goal = ((payload or {}).get("goal") or "").strip()
    if not goal:
        raise MikaError("payload.goal không được rỗng")

    s = get_settings()
    task = await client.run_task(goal)
    task_id = str(task.get("task_id") or task.get("id"))
    if job is not None and db is not None:
        outbox.mark_progress(db, job, 25)

    data = await client.wait_until_done(
        task_id, deadline_s=s.mika_task_timeout_s, poll_s=s.mika_poll_seconds,
    )
    status = str(data.get("status") or "")
    if status != "done":
        raise MikaError(
            f"Task {status}: {data.get('reason') or data.get('error') or 'không rõ lý do'}"
        )
    if job is not None and db is not None:
        outbox.mark_progress(db, job, 100)
    logger.info("mika task %s done (goal=%.60s)", task_id, goal)
    return {"task_id": task_id, "status": status, "task": data}
