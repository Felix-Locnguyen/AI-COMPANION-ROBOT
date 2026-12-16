"""WP-10 — Telegram: allowlist · process_update · backoff · handler trả lời."""
import asyncio

import httpx

from app.core.config import get_settings
from app.services.channels import telegram as tg
from app.services.providers import factory
from app.services.providers.base import AIProvider, AIResult


# ---------- allowlist + process_update ----------

def test_allowed_ids_parse():
    assert tg.allowed_ids("1, 2,30") == {1, 2, 30}
    assert tg.allowed_ids("") == set()
    assert tg.allowed_ids("abc,,") == set()


def test_process_update_tu_choi_khi_allowlist_rong():
    upd = {"message": {"chat": {"id": 999}, "text": "hello"}}
    assert tg.process_update(upd, set()) is None        # AC: rỗng → từ chối tất cả


def test_process_update_chi_nhan_user_quyen():
    upd = {"message": {"chat": {"id": 42}, "text": "nhắc thuốc"}}
    assert tg.process_update(upd, {42}) == {"chat_id": 42, "text": "nhắc thuốc"}
    assert tg.process_update(upd, {7}) is None           # không trong allowlist
    # bỏ qua update không phải tin nhắn / tin rỗng
    assert tg.process_update({"callback_query": {}}, {42}) is None
    assert tg.process_update({"message": {"chat": {"id": 42}, "text": "  "}}, {42}) is None


def test_backoff_tang_va_cap():
    assert tg.backoff_seconds(0) == 0.0
    assert tg.backoff_seconds(1) == 15.0
    assert tg.backoff_seconds(2) == 30.0
    assert tg.backoff_seconds(10) == tg.BACKOFF_MAX_S     # cap 300s


def test_start_telegram_tat_khi_khong_co_token(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "telegram_bot_token", "")
    assert tg.start_telegram() is None                    # G4: token rỗng → tắt


# ---------- handler: chat pipeline → sendMessage ----------

def test_handler_tra_loi_ve_dung_chat(client, db, monkeypatch):
    # token để handler chạy
    s = get_settings()
    monkeypatch.setattr(s, "telegram_bot_token", "BOT-TEST")

    # provider fake trả lời nhanh
    class _Ok(AIProvider):
        async def generate(self, *a, **k):
            return AIResult(reply="Bạn khỏe không!", post_expression="happy",
                            input_tokens=1, output_tokens=1)

    monkeypatch.setattr(factory, "get_provider", lambda n, api_key=None: _Ok())

    # mock httpx → bắt sendMessage
    sent = []

    class _Resp:
        status_code = 200
        content = b"{}"

        def raise_for_status(self):
            pass

        def json(self):
            return {"ok": True}

    class _Client:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None, **kw):
            sent.append({"url": url, "json": json})
            return _Resp()

    monkeypatch.setattr(httpx, "AsyncClient", _Client)

    result = asyncio.run(tg.handle_telegram_chat(
        {"chat_id": 4242, "text": "xin chào bot"}, db=db,
    ))
    assert result["chat_id"] == 4242
    assert result["reply_length"] > 0
    assert any("sendMessage" in item["url"] for item in sent)
    msg = next(item for item in sent if "sendMessage" in item["json"] or
               (item["json"] and "text" in item["json"]))
    assert msg["json"]["chat_id"] == 4242               # trả về ĐÚNG chat
    assert msg["json"]["text"] == "Bạn khỏe không!"


def test_handler_thieu_token_loi_ro(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "telegram_bot_token", "")
    try:
        asyncio.run(tg.handle_telegram_chat({"chat_id": 1, "text": "x"}, db=None))
    except RuntimeError as e:
        assert "TELEGRAM_BOT_TOKEN" in str(e)
    else:
        raise AssertionError("phải ném RuntimeError khi thiếu token")
