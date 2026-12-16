"""Worker jobs: claim → chạy handler → chuyển trạng thái.

Chạy như asyncio task trong FastAPI lifespan. `run_once()` tách riêng để test
gọi trực tiếp (không cần vòng lặp). Handler đăng ký qua `register(kind, fn)` —
WP-07 sẽ đăng ký `mika_run_task` vào đây.
"""
import asyncio
import inspect
import logging
from typing import Awaitable, Callable

from app.db.session import SessionLocal
from app.models.job import Job
from app.services.jobs import outbox

logger = logging.getLogger("app.jobs")

Handler = Callable[..., Awaitable[dict]]
_HANDLERS: dict[str, Handler] = {}


def register(kind: str, handler: Handler) -> None:
    _HANDLERS[kind] = handler


def known_kinds() -> list[str]:
    return sorted(_HANDLERS)


def get_handler(kind: str) -> Handler | None:
    return _HANDLERS.get(kind)


async def _echo(payload: dict, **kwargs) -> dict:
    """Handler mặc định cho demo/test — trả nguyên payload."""
    return {"echo": payload}


register("echo", _echo)

# Handler phone (WP-07) — import ở đây để đăng ký khi worker được nạp;
# mika.tasks chỉ phụ thuộc outbox/client (không vòng tròn).
from app.services.mika.tasks import mika_run_task_handler  # noqa: E402

register("mika_run_task", mika_run_task_handler)

# Handler trigger (WP-09)
from app.services.triggers.handler import trigger_run_handler  # noqa: E402

register("trigger_run", trigger_run_handler)

# Handler Telegram (WP-10) — chat pipeline + sendMessage
from app.services.channels.telegram import handle_telegram_chat  # noqa: E402

register("telegram_chat", handle_telegram_chat)


async def run_once() -> bool:
    """Nhận tối đa 1 job và chạy nó. Trả về True nếu có job được xử lý."""
    db = SessionLocal()
    try:
        outbox.recover_stale(db)
        job = outbox.claim_next(db)
        if job is None:
            return False
        outbox.mark_running(db, job)
        handler = get_handler(job.kind)
        if handler is None:
            outbox.mark_failed(db, job, f"không có handler cho kind '{job.kind}'")
            return True
        try:
            result = handler(job.payload or {}, job=job, db=db)
            if inspect.isawaitable(result):
                result = await result
            outbox.mark_succeeded(db, job, result if isinstance(result, dict) else {"result": result})
        except Exception as e:                    # handler lỗi → retry / dead
            logger.warning("job #%s (%s) lỗi: %s", job.id, job.kind, e)
            outbox.mark_failed(db, job, str(e))
        return True
    finally:
        db.close()


async def _loop(poll_seconds: float) -> None:
    logger.info("job worker started (poll=%.2fs)", poll_seconds)
    while True:
        try:
            processed = await run_once()
        except Exception as e:                    # không để worker chết
            logger.error("job worker lỗi lặp: %s", e)
            processed = False
        if not processed:
            await asyncio.sleep(poll_seconds)
        # có job → claim tiếp ngay (không ngủ)


def start_worker() -> asyncio.Task:
    from app.core.config import get_settings
    poll = get_settings().jobs_poll_seconds
    return asyncio.create_task(_loop(poll))


async def stop_worker(task: asyncio.Task) -> None:
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    logger.info("job worker stopped")
