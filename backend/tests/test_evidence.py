"""WP-11 — EvidenceLedger + AnswerSources (grounding)."""
import json

from sqlalchemy import select

from app.models import UsageLog
from app.schemas.chat import SourceOut
from app.services import chat_service
from app.services.agent.answers import MAX_SOURCES, build_sources
from app.services.agent.evidence import Evidence, collect_evidence
from app.services.providers import factory
from app.services.providers.base import AIProvider, AIResult
from app.services.tools import ToolCallLog


def _call(name, result, ok=True):
    return ToolCallLog(name=name, parameters={}, result=json.dumps(result),
                       duration_ms=1, ok=ok)


# ---------- collect_evidence ----------

def test_collect_tu_web_search_va_fetch_page_cung_luot():
    calls = [
        _call("web_search", {"ok": True, "results": [
            {"title": "BTC", "url": "https://a.example/btc", "snippet": "giá"},
            {"title": "BTC2", "url": "https://b.example/btc", "snippet": "2"},
        ]}),
        _call("fetch_page", {"ok": True, "url": "https://c.example/p",
                             "content": "nội dung trang"}),
        _call("web_search", {"ok": False, "error": "SearXNG down"}, ok=True),  # ok=False nội dung
        _call("fetch_page", {"ok": False, "url": "https://x.example"}, ok=True),
        _call("web_search", {"ok": True, "results": []}),                    # không có kết quả
        _call("web_search", {"ok": True, "results": [{"title": "Lỗi JSON"}]}, ok=False),  # call lỗi
    ]
    ev = collect_evidence(calls, run_id="run-xyz")
    assert [e.url for e in ev] == [
        "https://a.example/btc", "https://b.example/btc", "https://c.example/p",
    ]
    assert [e.tool for e in ev] == ["web_search", "web_search", "fetch_page"]
    assert all(e.run_id == "run-xyz" for e in ev)
    assert ev[2].snippet.startswith("nội dung")            # fetch_page giữ head content


def test_collect_khong_bia_nguon_gia():
    assert collect_evidence([], run_id="r") == []
    # JSON hỏng → bỏ qua, không nổ
    bad = ToolCallLog(name="web_search", parameters={}, result="{không phải json",
                      duration_ms=1, ok=True)
    assert collect_evidence([bad], run_id="r") == []


# ---------- build_sources ----------

def test_build_sources_dedupe_va_cap():
    ev = [Evidence("web_search", f"https://x.example/{i}", f"T{i}", run_id="r")
          for i in range(8)]
    ev.insert(1, Evidence("web_search", "https://x.example/0", "Trùng", run_id="r"))
    out = build_sources(ev)
    assert len(out) == MAX_SOURCES                       # cap 5
    assert len({s.url for s in out}) == MAX_SOURCES      # không trùng URL
    assert out[0].tool == "web_search" and out[0].run_id == "r"


def test_build_sources_rong_khi_khong_co_bang_chung():
    assert build_sources([]) == []                       # không gắn nguồn giả


def test_source_out_c_co_tool_va_run_id():
    s = SourceOut(title="T", url="https://t.example")
    assert s.tool == "web_search" and s.run_id is None   # mặc định backward-compat
    s2 = SourceOut(title="F", url="https://f.example", tool="fetch_page", run_id="abc")
    assert s2.model_dump()["tool"] == "fetch_page"


# ---------- tích hợp: chat có cả 2 tool ----------

class _TwoToolProvider(AIProvider):
    async def generate(self, model, system_prompt, history, temperature,
                       tools=None, execute_tool=None):
        await execute_tool("web_search", {"query": "python", "max_results": 5})
        await execute_tool("fetch_page", {"url": "https://vi.wikipedia.org/wiki/Python"})
        return AIResult(reply="Python là ngôn ngữ phổ biến.",
                        post_expression="happy", input_tokens=5, output_tokens=5)


def test_chat_sources_gom_ca_search_va_fetch(client, db, monkeypatch):
    async def fake_search(args):
        return {"ok": True, "results": [
            {"title": "Python", "url": "https://python.org", "snippet": "trang chủ"},
            {"title": "Docs", "url": "https://docs.python.org", "snippet": "tài liệu"},
        ]}

    async def fake_fetch(args):
        return {"ok": True, "url": "https://vi.wikipedia.org/wiki/Python",
                "content": "Python là ngôn ngữ lập trình hướng đối tượng..."}

    monkeypatch.setattr(chat_service, "web_search", fake_search)
    monkeypatch.setattr(chat_service, "fetch_page", fake_fetch)
    monkeypatch.setattr(factory, "get_provider",
                        lambda name, api_key=None: _TwoToolProvider())

    res = client.post("/api/chat", json={"message": "giới thiệu python"})
    assert res.status_code == 200
    assert res.json()["source"] == "ai"

    sources = res.json()["sources"]
    urls = [s["url"] for s in sources]
    assert urls == ["https://python.org", "https://docs.python.org",
                    "https://vi.wikipedia.org/wiki/Python"]   # cả 2 tool, đúng thứ tự
    tools = [s["tool"] for s in sources]
    assert tools == ["web_search", "web_search", "fetch_page"]

    run_id = db.scalar(select(UsageLog.run_id).order_by(UsageLog.id.desc()).limit(1))
    assert all(s["run_id"] == run_id for s in sources)         # truy vết về lượt chat


def test_chat_khong_tool_thi_sources_rong(client, monkeypatch):
    class _NoTool(AIProvider):
        async def generate(self, *a, **k):
            return AIResult(reply="chỉ nói", post_expression="idle",
                            input_tokens=1, output_tokens=1)

    monkeypatch.setattr(factory, "get_provider",
                        lambda name, api_key=None: _NoTool())
    res = client.post("/api/chat", json={"message": "chào"})
    assert res.status_code == 200
    assert res.json()["sources"] == []
