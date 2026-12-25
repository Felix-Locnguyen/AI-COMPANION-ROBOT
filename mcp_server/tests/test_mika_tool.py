"""Unit test `mika_control` — mock HTTP bằng respx (không đụng phone thật).

Cover T3.2 (happy path) + T3.5 (goal rỗng · sai token · offline · timeout).
"""
import json

import httpx
import pytest
import respx

from mika_client import MikaClient, MikaError, get_client
from tools import mika_control

BASE = "http://phone.local:8765"


def result_of(coro) -> dict:
    import asyncio
    return json.loads(asyncio.run(coro))


# --- config env cho test -----------------------------------------------------

@pytest.fixture(autouse=True)
def mika_env(monkeypatch):
    monkeypatch.setenv("MIKA_BASE_URL", BASE)
    monkeypatch.setenv("MIKA_TOKEN", "tok-123")
    monkeypatch.setenv("MIKA_WAIT_S", "5")
    monkeypatch.setenv("MIKA_POLL_S", "0")


# --- T3.2 happy path ---------------------------------------------------------

@respx.mock
def test_run_task_done():
    respx.post(f"{BASE}/api/v1/tasks").mock(
        return_value=httpx.Response(201, json={"task_id": "t1", "status": "running"}))
    respx.post(f"{BASE}/api/v1/tasks/t1/wait").mock(
        return_value=httpx.Response(200, json={
            "task_id": "t1", "status": "done", "answer": "Android 15",
            "conversation": "c1"}))
    respx.get(f"{BASE}/api/v1/conversations/c1").mock(
        return_value=httpx.Response(200, json={"turns": [
            {"index": 0, "user_text": "mở Cài đặt", "outcome": "Android 15"}]}))

    out = result_of(mika_control("mở Cài đặt, đọc phiên bản Android"))
    assert out["ok"] is True and out["status"] == "done"
    assert out["reply"] == "Android 15"
    assert out["turns"][0]["outcome"] == "Android 15"


@respx.mock
def test_done_falls_back_to_turns_when_answer_missing():
    respx.post(f"{BASE}/api/v1/tasks").mock(
        return_value=httpx.Response(201, json={"task_id": "t2", "status": "running"}))
    respx.post(f"{BASE}/api/v1/tasks/t2/wait").mock(
        return_value=httpx.Response(200, json={
            "task_id": "t2", "status": "done", "conversation": "c2"}))
    respx.get(f"{BASE}/api/v1/conversations/c2").mock(
        return_value=httpx.Response(200, json={"turns": [
            {"index": 0, "user_text": "mở app", "outcome": "đã mở"}]}))

    out = result_of(mika_control("mở app"))
    assert out["ok"] is True and out["reply"] == "đã mở"
    assert out["turns"][0]["user_text"] == "mở app"


@respx.mock
def test_done_without_answer_or_turns():
    respx.post(f"{BASE}/api/v1/tasks").mock(
        return_value=httpx.Response(201, json={"task_id": "t3", "status": "running"}))
    respx.post(f"{BASE}/api/v1/tasks/t3/wait").mock(
        return_value=httpx.Response(200, json={"task_id": "t3", "status": "done"}))

    out = result_of(mika_control("mở app"))
    assert out["ok"] is True and out["reply"]
    assert out["turns"] == []


# --- T3.5 goal rỗng ----------------------------------------------------------

def test_empty_goal_no_http():
    out = result_of(mika_control("   "))
    assert out["ok"] is False and out["status"] == "error"
    assert "rỗng" in out["note"]


# --- T3.5 sai token (401) ----------------------------------------------------

@respx.mock
def test_bad_token():
    respx.post(f"{BASE}/api/v1/tasks").mock(
        return_value=httpx.Response(401, text="invalid token"))
    out = result_of(mika_control("mở Cài đặt"))
    assert out["ok"] is False and out["status"] == "error"
    assert "401" in out["note"]


# --- T3.5 offline (connect error) --------------------------------------------

@respx.mock
def test_offline():
    respx.post(f"{BASE}/api/v1/tasks").mock(
        side_effect=httpx.ConnectError("connection refused"))
    out = result_of(mika_control("mở Cài đặt"))
    assert out["ok"] is False and out["status"] == "error"
    assert "Không kết nối được Mika" in out["note"]


# --- T3.5 timeout (quá deadline) ---------------------------------------------

@respx.mock
def test_timeout(monkeypatch):
    respx.post(f"{BASE}/api/v1/tasks").mock(
        return_value=httpx.Response(201, json={"task_id": "t9", "status": "running"}))
    # /wait luôn trả running → wait_until_done hết deadline
    respx.post(f"{BASE}/api/v1/tasks/t9/wait").mock(
        return_value=httpx.Response(200, json={"task_id": "t9", "status": "running"}))
    respx.get(f"{BASE}/api/v1/tasks/t9").mock(
        return_value=httpx.Response(200, json={"task_id": "t9", "status": "running"}))
    monkeypatch.setenv("MIKA_WAIT_S", "0")  # deadline 0 → MikaError ngay

    out = result_of(mika_control("task dài"))
    assert out["ok"] is False and out["status"] == "error"
    assert "chưa xong sau" in out["note"]


# --- env thiếu → client None --------------------------------------------------

def test_get_client_none_when_env_missing(monkeypatch):
    monkeypatch.delenv("MIKA_BASE_URL", raising=False)
    monkeypatch.delenv("MIKA_TOKEN", raising=False)
    assert get_client() is None
