"""WP-02 — AgentLoop + run_events + replay endpoint."""
from sqlalchemy import select

from app.models import RunEvent, UsageLog
from app.services import chat_service
from app.services.providers import factory
from app.services.providers.base import AIProvider, AIResult, AIStreamChunk, ProviderError


class _StreamToolProvider(AIProvider):
    """Gọi tool trước, rồi stream JSON reply (2 delta) + result."""

    def __init__(self):
        self.seen_tools = None

    async def generate(self, *args, **kwargs):          # abstract — không dùng
        raise AssertionError("chat phải đi qua generate_stream (WP-02)")

    async def generate_stream(self, model, system_prompt, history, temperature,
                              tools=None, execute_tool=None):
        self.seen_tools = tools
        await execute_tool("web_search", {"query": "x", "max_results": 1})
        yield AIStreamChunk(delta='{"reply": "chào ')
        yield AIStreamChunk(delta='bạn", "postExpression": "happy"}')
        yield AIStreamChunk(result=AIResult(
            reply="chào bạn", post_expression="happy",
            input_tokens=7, output_tokens=3,
        ))


class _BoomProvider(AIProvider):
    async def generate(self, *args, **kwargs):
        raise ProviderError("mất mạng", retryable=False)

    async def generate_stream(self, *args, **kwargs):
        # lỗi TRƯỚC delta nào — y như behavior generate() ném ra
        raise ProviderError("mất mạng", retryable=False)
        yield  # pragma: no cover — làm async gen


def _fake_web_search(monkeypatch):
    async def fake(args):
        return {"ok": True, "results": [{"title": "T", "url": "https://t.example",
                                         "snippet": "s"}]}
    monkeypatch.setattr(chat_service, "web_search", fake)


def test_run_events_ghi_day_du_va_seq_tang(client, db, monkeypatch):
    _fake_web_search(monkeypatch)
    provider = _StreamToolProvider()
    monkeypatch.setattr(factory, "get_provider", lambda name, api_key=None: provider)

    res = client.post("/api/chat", json={"message": "kiểm thử run_events"})
    assert res.status_code == 200
    assert res.json()["source"] == "ai"
    assert res.json()["reply"] == "chào bạn"           # extractor trong loop vẫn đúng

    run_id = db.scalar(select(UsageLog.run_id).order_by(UsageLog.id.desc()).limit(1))
    assert run_id
    events = db.scalars(
        select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)
    ).all()

    kinds = [e.kind for e in events]
    assert kinds[0] == "meta"
    assert "tool_call" in kinds and "tool_result" in kinds
    assert kinds.count("delta") == 2
    assert [e.seq for e in events] == list(range(1, len(events) + 1))   # seq tăng dần
    # delta ghi text visible (đã extract khỏi JSON envelope)
    deltas = [e.payload["text"] for e in events if e.kind == "delta"]
    assert "".join(deltas) == "chào bạn"
    # tool_call ghi args
    tc = next(e for e in events if e.kind == "tool_call")
    assert tc.payload["name"] == "web_search"


def test_replay_endpoint_tra_danh_sach_theo_seq(client, db, monkeypatch):
    _fake_web_search(monkeypatch)
    monkeypatch.setattr(factory, "get_provider",
                        lambda name, api_key=None: _StreamToolProvider())
    client.post("/api/chat", json={"message": "xem replay"})
    run_id = db.scalar(select(UsageLog.run_id).order_by(UsageLog.id.desc()).limit(1))

    res = client.get(f"/api/runs/{run_id}/events")
    assert res.status_code == 200
    data = res.json()
    assert [e["seq"] for e in data] == list(range(1, len(data) + 1))
    assert data[0]["kind"] == "meta"
    assert {"seq", "kind", "payload", "created_at"} <= set(data[0])
    # run_id lạ → [] (không 404)
    assert client.get("/api/runs/khong-ton-tai/events").json() == []


def test_loi_truoc_delta_ghi_event_error(client, db, monkeypatch):
    monkeypatch.setattr(factory, "get_provider",
                        lambda name, api_key=None: _BoomProvider())

    res = client.post("/api/chat", json={"message": "chào"})
    assert res.status_code == 200
    assert res.json()["source"] == "fallback"

    run_id = db.scalar(select(UsageLog.run_id).order_by(UsageLog.id.desc()).limit(1))
    events = db.scalars(
        select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)
    ).all()
    kinds = [e.kind for e in events]
    assert "error" in kinds
    err = next(e for e in events if e.kind == "error")
    assert "mất mạng" in err.payload["message"]
