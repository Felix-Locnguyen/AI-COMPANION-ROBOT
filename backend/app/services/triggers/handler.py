"""WP-09 — handler job `trigger_run`: ghi nhận trigger đã bắn.

MVP: trả kết quả (AC: đúng giờ tạo job). Gửi notification/nhắc việc thật
đến người dùng là phase sau (cần kênh đẩy: TTS robot / Telegram — WP-10).
"""
import logging
from datetime import datetime

logger = logging.getLogger("app.triggers")


async def trigger_run_handler(payload: dict, *, job=None, db=None) -> dict:
    data = dict(payload or {})
    data["fired_at"] = datetime.now().astimezone().isoformat()
    logger.info("trigger fired: %s", data)
    return data
