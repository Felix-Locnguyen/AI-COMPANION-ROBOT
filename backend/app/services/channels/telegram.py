"""WP-10 — Telegram channel ingress (G4).

- Long-poll getUpdates → job `telegram_chat` → chạy pipeline chat → sendMessage.
- ALLOWLIST: `TELEGRAM_ALLOWED_USER_IDS` (phẩy) — **RỖNG → từ chối TẤT CẢ** (AC).
- Backoff khi lỗi mạng (không spam), skip backlog ở lần poll đầu (không replay
  tin cũ sau khi restart).
- Token rỗng → start_telegram() trả None (tắt hoàn toàn).
"""
import asyncio
import logging

import httpx

from app.core.config import get_settings

logger = logging.getLogger("app.telegram")

API = "https://api.telegram.org/bot{token}/{method}"
BACKOFF_BASE_S = 15.0
BACKOFF_MAX_S = 300.0


def allowed_ids(csv: str) -> set[int]:
    out: set[int] = set()
    for part in (csv or "").split(","):
        part = part.strip()
        if part.isdigit():
            out.add(int(part))
    return out


def process_update(update: dict, allowed: set[int]) -> dict | None:
    """Lọc update → {chat_id, text} hợp lệ; KHÔNG có quyền → None (deny-by-default)."""
    msg = (update or {}).get("message") or (update or {}).get("edited_message")
    if not isinstance(msg, dict):
        return None
    chat_id = ((msg.get("chat") or {}).get("id"))
    text = (msg.get("text") or "").strip()
    if chat_id is None or not text:
        return None
    if int(chat_id) not in allowed:            # allowlist rỗng → mọi tin đều bị loại
        logger.info("bỏ tin từ chat %s (không trong allowlist)", chat_id)
        return None
    return {"chat_id": int(chat_id), "text": text}


async def _api(token: str, method: str, **params) -> dict:
    url = API.format(token=token, method=method)
    async with httpx.AsyncClient(timeout=15.0) as client:
        res = await client.post(url, json=params)
        res.raise_for_status()
        return res.json()


async def fetch_updates(token: str, offset: int, timeout: int = 0) -> list[dict]:
    data = await _api(token, "getUpdates", offset=offset, timeout=timeout,
                      allowed_updates=["message"])
    return data.get("result") or []


async def send_reply(token: str, chat_id: int, text: str) -> None:
    await _api(token, "sendMessage", chat_id=chat_id, text=text[:4000])


def backoff_seconds(failures: int) -> float:
    """15s → 30s → … cap 300s (AC: lỗi mạng → backoff, không spam)."""
    if failures <= 0:
        return 0.0
    return min(BACKOFF_BASE_S * (2 ** (failures - 1)), BACKOFF_MAX_S)


async def handle_telegram_chat(payload: dict, *, job=None, db=None) -> dict:
    """Handler job `telegram_chat`: chạy pipeline chat rồi trả lời về đúng chat."""
    settings = get_settings()
    if not settings.telegram_bot_token:
        raise RuntimeError("Chưa cấu hình TELEGRAM_BOT_TOKEN")
    chat_id = int(payload["chat_id"])
    text = str(payload["text"])

    from app.db.seed import get_default_user
    from app.schemas.chat import ChatRequest
    from app.services import chat_service

    request = ChatRequest(conversation_id=None, message=text, input_source="text")
    prepared = await chat_service.prepare(db, request, get_default_user(db))
    reply = ""
    async for event in chat_service.send_message_stream(db, prepared):
        if event["type"] == "done":
            reply = event["data"].reply
    await send_reply(settings.telegram_bot_token, chat_id, reply)
    logger.info("telegram chat %s ← trả lời %d ký tự", chat_id, len(reply))
    return {"chat_id": chat_id, "reply_length": len(reply)}


async def _loop() -> None:
    settings = get_settings()
    token = settings.telegram_bot_token
    allowed = allowed_ids(settings.telegram_allowed_user_ids)
    offset = 0
    primed = False                 # lần đầu: chỉ ack backlog, không replay tin cũ
    failures = 0
    logger.info("telegram poller started (allowlist=%d user)", len(allowed))
    while True:
        try:
            updates = await fetch_updates(token, offset, timeout=0)
            if not primed:
                offset = (updates[-1]["update_id"] + 1) if updates else offset
                primed = True
                if updates:
                    logger.info("bỏ qua %d tin backlog khi khởi động", len(updates))
                continue
            for upd in updates:
                offset = upd["update_id"] + 1
                item = process_update(upd, allowed)
                if item is None:
                    continue
                from app.db.session import SessionLocal
                from app.services.jobs import outbox
                db = SessionLocal()
                try:
                    outbox.enqueue(db, "telegram_chat", item, max_attempts=2)
                finally:
                    db.close()
            failures = 0
            await asyncio.sleep(settings.telegram_poll_seconds)
        except Exception as e:
            failures += 1
            wait = backoff_seconds(failures)
            logger.warning("telegram poll lỗi (x%d), chờ %.0fs: %s",
                           failures, wait, e)
            await asyncio.sleep(wait)


def start_telegram() -> asyncio.Task | None:
    if not get_settings().telegram_bot_token:
        logger.info("telegram tắt (chưa có TELEGRAM_BOT_TOKEN)")
        return None
    return asyncio.create_task(_loop())


async def stop_telegram(task: asyncio.Task | None) -> None:
    if task is None:
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    logger.info("telegram poller stopped")
