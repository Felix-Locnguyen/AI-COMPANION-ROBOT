"""WP-07 — Mika REST client + phone_control tool + /api/tasks gating."""
import asyncio

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.models import Job
from app.services import chat_service
from app.services.jobs import outbox
from app.services.jobs import worker as jobs_worker
from app.services.mika.client import MikaClient, get_client
from app.services.mika.phone_tool import PHONE_CONTROL_SPEC, phone_control
from app.services.mika.tasks import mika_run_task_handler  # noqa: F401


@pytest.fixture()
def jobs_session(db, monkeypatch, test_engine):
    """Worker.run_once → SessionLocal trỏ về test DB (như test_jobs)."""
    sm = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr("app.services.jobs.worker.SessionLocal", sm)
    return db


def _cfg_mika(monkeypatch, enabled=True, base="http://192.168.1.50:8765", token="tok123"):
    s = get_settings()
    monkeypatch.setattr(s, "mika_enabled", enabled)
    monkeypatch.setattr(s, "mika_base_url", base)
    monkeypatch.setattr(s, "mika_token", token)
    return s


class _FakeResp:
    def __init__(self, data, status=200):
        self._d = data
        self.status_code = status
        self.content = b"{}"

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=None, response=self)

    def json(self):
        return self._d


def _fake_mika_httpx(monkeypatch, *, final_status="done", task_extra=None):
    """Mô phỏng Mika REST: POST /tasks → 201; /wait → trạng thái cuối."""
    calls = []

    class FakeClient:
        def __init__(self, **kw):
            self.headers = kw.get("headers", {})

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def request(self, method, url, json=None, **kw):
            calls.append({"method": method, "url": url, "json": json,
                          "headers": dict(self.headers)})
            if method == "POST" and url.endswith("/api/v1/tasks"):
                return _FakeResp({"task_id": "t-1", "status": "starting"})
            if "/wait" in url:
                body = {"task_id": "t-1", "status": final_status}
                if task_extra:
                    body.update(task_extra)
                return _FakeResp(body)
            if "/tasks/" in url:
                return _FakeResp({"task_id": "t-1", "status": final_status})
            if url.endswith("/api/v1/device"):
                return _FakeResp({"status": "state", "interactive": False, "ready": False})
            if url.endswith("/api/v1/device/wake"):
                return _FakeResp({"status": "awake", "interactive": True, "ready": False})
            raise AssertionError(f"URL bất ngờ: {url}")

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    return calls


# ---------- client ----------

def test_client_gui_dung_url_headers(monkeypatch):
    _cfg_mika(monkeypatch)
    calls = _fake_mika_httpx(monkeypatch)
    client = get_client()
    assert isinstance(client, MikaClient)

    task = asyncio.run(client.run_task("mở Cài đặt"))
    assert task["task_id"] == "t-1"
    assert calls[0]["url"] == "http://192.168.1.50:8765/api/v1/tasks"
    assert calls[0]["headers"]["Authorization"] == "Bearer tok123"
    assert calls[0]["json"] == {"goal": "mở Cài đặt"}

    data = asyncio.run(client.wait_until_done("t-1", deadline_s=10, poll_s=0))
    assert data["status"] == "done"


def test_client_state_va_wake_device(monkeypatch):
    _cfg_mika(monkeypatch)
    calls = _fake_mika_httpx(monkeypatch)
    client = get_client()

    state = asyncio.run(client.device_state())
    wake = asyncio.run(client.wake_device())

    assert state["interactive"] is False
    assert wake["status"] == "awake"
    assert calls[-2]["url"].endswith("/api/v1/device")
    assert calls[-1]["url"].endswith("/api/v1/device/wake")


def test_get_client_none_khi_thieu_cau_hinh(monkeypatch):
    _cfg_mika(monkeypatch, base="", token="")
    assert get_client() is None
    _cfg_mika(monkeypatch, enabled=False)
    assert get_client() is None


# ---------- worker handler ----------

def test_handler_chay_den_khi_xong(monkeypatch, jobs_session):
    _cfg_mika(monkeypatch)
    _fake_mika_httpx(monkeypatch, task_extra={"result": {"summary": "đã mở Cài đặt"}})
    job, _ = outbox.enqueue(jobs_session, "mika_run_task", {"goal": "mở Cài đặt"})

    assert asyncio.run(jobs_worker.run_once()) is True
    jobs_session.refresh(job)
    assert job.status == "succeeded"
    assert job.progress == 100
    assert job.result["task_id"] == "t-1"
    assert job.result["task"]["result"]["summary"] == "đã mở Cài đặt"


def test_handler_thieu_cau_hinh_loi_ro(monkeypatch, jobs_session):
    _cfg_mika(monkeypatch, base="", token="")
    job, _ = outbox.enqueue(jobs_session, "mika_run_task", {"goal": "x"},
                            max_attempts=1)
    asyncio.run(jobs_worker.run_once())
    jobs_session.refresh(job)
    assert job.status == "dead"                     # max_attempts=1 → không retry
    assert "MIKA_BASE_URL" in job.error or "cấu hình" in job.error


# ---------- phone_control tool ----------

@pytest.mark.asyncio
async def test_phone_tool_thanh_cong_tra_ket_qua(monkeypatch):
    _cfg_mika(monkeypatch)
    _fake_mika_httpx(monkeypatch, task_extra={"result": {"summary": "OK"}})
    out = await phone_control({"goal": "mở Cài đặt"})
    assert out["ok"] is True and out["status"] == "done"
    assert out["result"]["result"]["summary"] == "OK"


@pytest.mark.asyncio
async def test_phone_tool_wake_va_state(monkeypatch):
    _cfg_mika(monkeypatch)
    _fake_mika_httpx(monkeypatch)

    wake = await phone_control({"action": "wake"})
    state = await phone_control({"action": "state"})

    assert wake["ok"] is True and wake["result"]["status"] == "awake"
    assert state["ok"] is True and state["result"]["interactive"] is False


@pytest.mark.asyncio
async def test_phone_tool_loi_khong_no_chat(monkeypatch):
    _cfg_mika(monkeypatch, base="", token="")
    out = await phone_control({"goal": "mở Cài đặt"})
    assert out["ok"] is False and "chưa kết nối" in out["note"]


@pytest.mark.asyncio
async def test_phone_tool_task_that_bai_tra_status(monkeypatch):
    _cfg_mika(monkeypatch)
    _fake_mika_httpx(monkeypatch, final_status="failed",
                     task_extra={"reason": "Chưa có mô hình chính"})
    out = await phone_control({"goal": "x"})
    assert out["ok"] is False and out["status"] == "failed"
    assert "mô hình" in out["reason"]


def test_tool_phone_chi_dang_khi_cau_hinh(monkeypatch):
    _cfg_mika(monkeypatch, base="", token="")
    specs = chat_service._build_tool_executor().specs_for_model()
    names = [s["function"]["name"] for s in specs]
    assert "phone_control" not in names and "web_search" in names

    _cfg_mika(monkeypatch)
    specs = chat_service._build_tool_executor().specs_for_model()
    names = [s["function"]["name"] for s in specs]
    assert "phone_control" in names


# ---------- API gating + kind ----------

def test_api_tasks_tao_mika_kind(client, db, monkeypatch):
    _cfg_mika(monkeypatch)
    res = client.post("/api/tasks", json={
        "kind": "mika_run_task", "payload": {"goal": "mở Cài đặt"},
    })
    assert res.status_code == 201
    body = res.json()
    assert body["kind"] == "mika_run_task" and body["status"] == "pending"

    job = db.scalar(select(Job).where(Job.id == body["id"]))
    assert job.max_attempts == 1                  # phone task không retry


def test_api_tasks_an_khi_mika_disabled(client, monkeypatch):
    _cfg_mika(monkeypatch, enabled=False)
    assert client.post("/api/tasks",
                       json={"kind": "echo"}).status_code == 404
    assert client.get("/api/tasks/1").status_code == 404


def test_api_echo_van_duoc_khi_enabled(client):
    res = client.post("/api/tasks", json={"kind": "echo", "payload": {"a": 1}})
    assert res.status_code == 201                 # default mika_enabled=True
