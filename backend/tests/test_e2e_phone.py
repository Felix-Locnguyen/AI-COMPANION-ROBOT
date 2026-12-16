"""T2.7 — E2E mock phone (P2 done-criteria): chuỗi đầy đủ với Mika GIẢ.

Chain A: POST /api/tasks → worker → Mika REST (mock) → job succeeded → GET.
Chain B: chat → tool phone_control (mock Mika) → model trả lời CÓ kết quả phone.
Chain C: mika_enabled=false → tool ẩn + endpoint 404.
"""
import asyncio

import httpx
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.seed import get_default_user
from app.models import Job, ToolAudit
from app.services import chat_service
from app.services.jobs import outbox
from app.services.jobs import worker as jobs_worker
from app.services.providers import factory
from app.services.providers.base import AIProvider, AIResult


def _cfg(monkeypatch, enabled=True):
    s = get_settings()
    monkeypatch.setattr(s, "mika_enabled", enabled)
    monkeypatch.setattr(s, "mika_base_url", "http://192.168.1.50:8765")
    monkeypatch.setattr(s, "mika_token", "e2e-token")
    return s


class _Resp:
    def __init__(self, data, status=200):
        self._d = data
        self.status_code = status
        self.content = b"{}"

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("x", request=None, response=self)

    def json(self):
        return self._d


def _mock_mika(monkeypatch, *, result_summary="Đã mở Cài đặt, phiên bản Android 15"):
    """Mô phỏng Mika REST: tạo task → wait → done kèm kết quả."""
    state = {"calls": []}

    class _Client:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def request(self, method, url, json=None, **kw):
            if str(method).upper() == "POST":
                return await self.post(url, json=json, **kw)
            return await self.get(url, **kw)

        async def post(self, url, json=None, **kw):
            state["calls"].append(url)
            if url.endswith("/api/v1/tasks"):
                return _Resp({"task_id": "e2e-1", "status": "starting"})
            if "/wait" in url:
                return _Resp({"task_id": "e2e-1", "status": "done",
                              "result": {"summary": result_summary}})
            raise AssertionError(url)

        async def get(self, url, **kw):
            state["calls"].append(url)
            return _Resp({"task_id": "e2e-1", "status": "done",
                          "result": {"summary": result_summary}})

    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    return state


def _jobs_session(db, monkeypatch, test_engine):
    sm = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr("app.services.jobs.worker.SessionLocal", sm)
    return db


# ---------- Chain A: API → job → worker → Mika (mock) → GET ----------

def test_e2e_api_task_den_bang_worker(client, db, monkeypatch, test_engine):
    _cfg(monkeypatch)
    _mock_mika(monkeypatch)
    _jobs_session(db, monkeypatch, test_engine)

    res = client.post("/api/tasks", json={
        "kind": "mika_run_task",
        "payload": {"goal": "mở Cài đặt, đọc phiên bản Android"},
    })
    assert res.status_code == 201
    job_id = res.json()["id"]

    assert asyncio.run(jobs_worker.run_once()) is True    # worker xử lý job

    got = client.get(f"/api/tasks/{job_id}").json()
    assert got["status"] == "succeeded"
    assert got["progress"] == 100
    assert got["result"]["task"]["result"]["summary"].startswith("Đã mở Cài đặt")


# ---------- Chain B: chat → phone_control → reply có kết quả ----------

class _PhoneCallingProvider(AIProvider):
    """Mô phỏng model: gọi tool phone_control rồi trả lời DỰA TRÊN kết quả."""

    async def generate(self, model, system_prompt, history, temperature,
                       tools=None, execute_tool=None):
        log = await execute_tool("phone_control",
                                 {"goal": "mở Cài đặt, đọc phiên bản Android"})
        assert log.ok is True
        assert '"status": "done"' in log.result or '"status":"done"' in log.result
        return AIResult(
            reply="Điện thoại đã mở Cài đặt. Phiên bản Android 15.",
            post_expression="happy", input_tokens=9, output_tokens=12,
        )


def test_e2e_chat_qua_dien_thoai_tra_loi_ket_qua(client, db, monkeypatch):
    _cfg(monkeypatch)
    _mock_mika(monkeypatch, result_summary="Android 15")
    monkeypatch.setattr(factory, "get_provider",
                        lambda n, api_key=None: _PhoneCallingProvider())

    res = client.post("/api/chat", json={"message": "mở cài đặt đọc phiên bản giúp tôi"})
    assert res.status_code == 200
    data = res.json()
    assert data["source"] == "ai"
    assert "Android 15" in data["reply"]                  # kết quả phone vào CÂU TRẢ LỜI (giọng)

    # dấu vết: tool_audit (WP-01) + run_events (WP-02) cho lượt này
    audit = db.scalar(select(ToolAudit).order_by(ToolAudit.id.desc()).limit(1))
    assert audit.tool_name == "phone_control" and audit.ok is True
    run_id = audit.run_id
    from app.models import RunEvent
    kinds = [e.kind for e in db.scalars(
        select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq))]
    assert "tool_call" in kinds and "tool_result" in kinds


# ---------- Chain C: tắt Mika ----------

def test_e2e_tat_mika_an_tool_va_endpoint(client, monkeypatch):
    _cfg(monkeypatch, enabled=False)
    specs = chat_service._build_tool_executor().specs_for_model()
    names = [s["function"]["name"] for s in specs]
    assert "phone_control" not in names
    assert client.post("/api/tasks", json={"kind": "echo"}).status_code == 404
