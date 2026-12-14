import asyncio
import time

from sqlalchemy import select

from app.models import Message, UsageLog
from app.services.fallback_brain import fallback_reply
from app.services.providers.base import ProviderError


def _post(client, message, conversation_id=None):
    return client.post("/api/chat",
                       json={"conversation_id": conversation_id, "message": message})


def test_chat_tao_phien_moi(client, fake_ai, db):
    res = _post(client, "Xin chào")
    assert res.status_code == 200
    data = res.json()
    assert data["conversation_id"] > 0
    assert data["message_id"] > 0
    assert data["reply"] == "Xin chào!"
    assert data["postExpression"] == "happy"
    assert data["source"] == "ai"

    messages = db.scalars(select(Message).order_by(Message.id)).all()
    assert [(m.role, m.content) for m in messages] == [
        ("user", "Xin chào"),
        ("assistant", "Xin chào!"),
    ]
    assert messages[1].source == "ai"
    assert messages[1].model_id is not None

    log = db.scalar(select(UsageLog))
    assert log.status == "success"
    assert log.input_tokens == 10 and log.output_tokens == 5
    assert log.message_id == messages[1].id
    assert log.latency_ms >= 0


def test_chat_gui_tiep_vao_phien_cu(client, fake_ai):
    first = _post(client, "Câu hỏi một").json()
    res = _post(client, "Câu hỏi hai", conversation_id=first["conversation_id"])
    assert res.status_code == 200
    assert res.json()["conversation_id"] == first["conversation_id"]

    # Lần gọi thứ 2: history có cặp hỏi–đáp đầu, kết thúc bằng tin hiện tại
    history = fake_ai.calls[1]["history"]
    assert history[0] == {"role": "user", "content": "Câu hỏi một"}
    assert history[1] == {"role": "assistant", "content": "Xin chào!"}
    assert history[-1] == {"role": "user", "content": "Câu hỏi hai"}


def test_chat_phien_khong_ton_tai_404(client, fake_ai):
    assert _post(client, "hello", conversation_id=999999).status_code == 404


def test_chat_message_rong_422(client, fake_ai):
    assert _post(client, "").status_code == 422
    assert _post(client, "   ").status_code == 422


def test_chat_message_qua_dai_422(client, fake_ai):
    assert _post(client, "x" * 2001).status_code == 422


def test_chat_bo_khoang_trang(client, fake_ai, db):
    res = _post(client, "  hello  ")
    assert res.status_code == 200
    first = db.scalars(select(Message).order_by(Message.id)).first()
    assert first.content == "hello"


def test_chat_ai_loi_fallback(client, fake_ai, db):
    fake_ai.error = ProviderError("hụt key", retryable=False)   # retryable=False → không chờ 1+2+4s

    res = _post(client, "chào bạn")
    assert res.status_code == 200
    data = res.json()
    assert data["source"] == "fallback"
    assert data["reply"] == fallback_reply("chào bạn")[0]
    assert data["postExpression"] == "happy"          # từ khóa "chào" → happy

    messages = db.scalars(select(Message).order_by(Message.id)).all()
    assert messages[1].model_id is None               # fallback thì model_id trống
    assert messages[1].source == "fallback"

    log = db.scalar(select(UsageLog))
    assert log.status == "error"
    assert log.error_message == "hụt key"
    assert log.model_id is not None                   # usage_logs.model_id NOT NULL


def test_chat_tre_hang_roi_fallback_trong_ngan_sach(client, db, monkeypatch):
    """Trần TỔNG 1 lượt chat (ai_total_timeout_seconds): generate treo →
    fallback trong ngân sách thay vì chờ hàng phút (S1)."""
    from app.core.config import get_settings
    from app.services import chat_service
    from app.services.providers import factory
    from app.services.providers.base import AIProvider, AIResult

    class HangingProvider(AIProvider):
        async def generate(self, model, system_prompt, history, temperature,
                           tools=None, execute_tool=None):
            await asyncio.sleep(5)          # treo lâu hơn ngân sách → bị wait_for cắt
            return AIResult(reply="không bao giờ tới", post_expression="idle")

    monkeypatch.setattr(
        factory, "get_provider", lambda name, api_key=None: HangingProvider()
    )
    settings = get_settings().model_copy(update={"ai_total_timeout_seconds": 0.05})
    monkeypatch.setattr(chat_service, "get_settings", lambda: settings)

    started = time.monotonic()
    res = _post(client, "câu hỏi khó gì đó")
    elapsed = time.monotonic() - started

    assert res.status_code == 200
    data = res.json()
    assert data["source"] == "fallback"
    assert elapsed < 2                      # không chờ 5s, càng không 127s

    log = db.scalar(select(UsageLog))
    assert log.status == "error"
    assert "quá thời gian" in (log.error_message or "")
