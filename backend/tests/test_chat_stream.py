"""S4 — POST /api/chat/stream (NDJSON): delta* → done; fallback; partial-finalize."""
import json

from app.services.providers import factory
from app.services.providers.base import AIProvider, AIResult, AIStreamChunk, ProviderError
from app.services.fallback_brain import fallback_reply


class StreamingFakeProvider(AIProvider):
    """Fake stream: yield các delta (JSON thô), rồi result hoặc lỗi (sau deltas)."""

    def __init__(self, deltas=(), result=None, error=None):
        self.deltas = list(deltas)
        self.result = result
        self.error = error
        self.generate_calls = 0

    async def generate(self, *args, **kwargs):          # abstract — không dùng trực tiếp
        self.generate_calls += 1
        if self.error is not None:
            raise self.error
        return self.result

    async def generate_stream(self, *args, **kwargs):
        for delta in self.deltas:
            yield AIStreamChunk(delta=delta)
        if self.error is not None:
            raise self.error
        if self.result is not None:
            yield AIStreamChunk(result=self.result)


def _patch(monkeypatch, provider):
    monkeypatch.setattr(factory, "get_provider", lambda name, api_key=None: provider)


def _events(resp):
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(line) for line in resp.text.splitlines() if line.strip()]


def test_stream_delta_roi_done(client, monkeypatch):
    """Hai delta (trích dần reply) rồi đúng một done đúng shape ChatResponse."""
    provider = StreamingFakeProvider(
        deltas=['{"reply": "Xin ch', 'ao!", "postExpression": "happy"}'],
        result=AIResult(reply="Xin chào!", post_expression="happy",
                        input_tokens=7, output_tokens=3),
    )
    _patch(monkeypatch, provider)

    resp = client.post("/api/chat/stream",
                       json={"conversation_id": None, "message": "hello"})
    events = _events(resp)

    deltas = [e for e in events if e["type"] == "delta"]
    dones = [e for e in events if e["type"] == "done"]
    assert [d["text"] for d in deltas] == ["Xin ch", "ao!"]
    assert len(dones) == 1 and events[-1]["type"] == "done"

    data = dones[0]["data"]
    assert set(data) == {"conversation_id", "message_id", "reply",
                         "postExpression", "source", "sources", "openUrl"}
    assert data["reply"] == "Xin chào!"            # done là bản đầy đủ,authoritative
    assert data["postExpression"] == "happy"
    assert data["source"] == "ai"


def test_stream_loi_truoc_delta_va_fallback(client, monkeypatch, db):
    """Lỗi trước delta nào → không delta, done source=fallback (như cũ)."""
    provider = StreamingFakeProvider(
        error=ProviderError("boom", retryable=False),
    )
    _patch(monkeypatch, provider)

    resp = client.post("/api/chat/stream",
                       json={"conversation_id": None, "message": "chào bạn"})
    events = _events(resp)

    assert not [e for e in events if e["type"] == "delta"]
    dones = [e for e in events if e["type"] == "done"]
    assert len(dones) == 1
    data = dones[0]["data"]
    assert data["source"] == "fallback"
    assert data["reply"] == fallback_reply("chào bạn")[0]


def test_stream_loi_sau_delta_partial_finalize(client, monkeypatch, db):
    """Lỗi SAU khi đã stream text → giữ partial (source=ai), không fallback."""
    from sqlalchemy import select
    from app.models import Message, UsageLog

    provider = StreamingFakeProvider(
        deltas=['{"reply": "đoạn đầu chưa xong'],
        error=ProviderError("mất kết nối giữa chừng", retryable=False),
    )
    _patch(monkeypatch, provider)

    resp = client.post("/api/chat/stream",
                       json={"conversation_id": None, "message": "hỏi khó"})
    events = _events(resp)

    deltas = [e for e in events if e["type"] == "delta"]
    assert [d["text"] for d in deltas] == ["đoạn đầu chưa xong"]
    dones = [e for e in events if e["type"] == "done"]
    assert len(dones) == 1
    data = dones[0]["data"]
    assert data["source"] == "ai"
    assert data["reply"] == "đoạn đầu chưa xong"

    # persist: assistant partial + usage error
    assistant = db.scalar(select(Message).where(Message.role == "assistant"))
    assert assistant.content == "đoạn đầu chưa xong"
    assert assistant.source == "ai"
    log = db.scalar(select(UsageLog))
    assert log.status == "error"
    assert "mất kết nối" in (log.error_message or "")


def test_stream_message_rong_422(client, monkeypatch):
    _patch(monkeypatch, StreamingFakeProvider())
    res = client.post("/api/chat/stream",
                      json={"conversation_id": None, "message": "   "})
    assert res.status_code == 422


def test_stream_phien_khong_ton_tai_404(client, monkeypatch):
    _patch(monkeypatch, StreamingFakeProvider())
    res = client.post("/api/chat/stream",
                      json={"conversation_id": 999999, "message": "hi"})
    assert res.status_code == 404
