"""WP-05 — jobs/outbox bền: enqueue/claim/retry/hồi phục + API /api/tasks."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.models import Job
from app.services.jobs import outbox, worker


@pytest.fixture()
def jobs_session(db, monkeypatch, test_engine):
    """Worker.run_once dùng SessionLocal — trỏ về test DB trong các test này."""
    sm = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr("app.services.jobs.worker.SessionLocal", sm)
    monkeypatch.setattr(outbox, "RETRY_BACKOFF_SECONDS", 0)   # retry ngay trong test
    return db


# ---------- outbox: enqueue / idempotency / claim ----------

def test_enqueue_va_idempotency(db):
    job1, created1 = outbox.enqueue(db, "echo", {"x": 1}, idempotency_key="k1")
    job2, created2 = outbox.enqueue(db, "echo", {"x": 2}, idempotency_key="k1")
    assert created1 is True
    assert created2 is False and job2.id == job1.id       # không tạo trùng
    assert db.scalar(select(Job)) is not None


def test_claim_chi_nhan_job_den_han(db):
    future = datetime.now(timezone.utc) + timedelta(hours=1)
    outbox.enqueue(db, "echo", run_at=future)
    assert outbox.claim_next(db) is None                  # chưa đến hạn
    outbox.enqueue(db, "echo", {"a": 1})
    job = outbox.claim_next(db)
    assert job is not None and job.status == "claimed"
    assert job.claimed_at is not None


def test_hai_worker_khong_nhan_cung_job(db, test_engine):
    """AC: 2 worker song song không xử lý cùng job (SKIP LOCKED)."""
    outbox.enqueue(db, "echo", {"n": 1})
    outbox.enqueue(db, "echo", {"n": 2})
    db2 = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)()
    try:
        j1 = outbox.claim_next(db)
        j2 = outbox.claim_next(db2)
        assert j1 is not None and j2 is not None
        assert j1.id != j2.id                            # mỗi worker 1 job
    finally:
        db2.close()


# ---------- worker: run_once + retry/hồi phục ----------

def test_run_once_echo_thanh_cong(jobs_session):
    outbox.enqueue(jobs_session, "echo", {"hello": "world"})
    assert asyncio.run(worker.run_once()) is True

    job = jobs_session.scalar(select(Job))
    jobs_session.refresh(job)
    assert job.status == "succeeded"
    assert job.progress == 100
    assert job.result == {"echo": {"hello": "world"}}
    assert job.finished_at is not None


def test_run_once_khong_co_job(jobs_session):
    assert asyncio.run(worker.run_once()) is False


def test_handler_loi_retry_roi_dead(jobs_session):
    async def boom(payload, **kwargs):
        raise RuntimeError("nổ")

    worker.register("boom", boom)
    outbox.enqueue(jobs_session, "boom", {}, max_attempts=3)

    asyncio.run(worker.run_once())                       # lần 1 → pending (attempts=1)
    job = jobs_session.scalar(select(Job))
    jobs_session.refresh(job)
    assert job.status == "pending" and job.attempts == 1
    assert "nổ" in job.error

    asyncio.run(worker.run_once())                       # lần 2 → attempts=2
    asyncio.run(worker.run_once())                       # lần 3 → dead
    jobs_session.refresh(job)
    assert job.status == "dead" and job.attempts == 3
    assert job.finished_at is not None


def test_recover_job_chet_khi_dang_chay(db):
    """AC hồi phục: kill worker giữa chừng → restart → running quá hạn → pending."""
    job, _ = outbox.enqueue(db, "echo", {})
    job.status = "running"
    job.claimed_at = datetime.now(timezone.utc) - timedelta(seconds=outbox.STALE_CLAIM_SECONDS + 60)
    job.started_at = job.claimed_at
    db.commit()

    assert outbox.recover_stale(db) == 1
    db.refresh(job)
    assert job.status == "pending"
    assert job.claimed_at is None and job.started_at is None


# ---------- API /api/tasks ----------

def test_api_tao_va_doc_task(client, db):
    res = client.post("/api/tasks", json={"kind": "echo", "payload": {"q": 1}})
    assert res.status_code == 201
    body = res.json()
    assert body["kind"] == "echo" and body["status"] == "pending"
    assert body["progress"] == 0

    res2 = client.get(f"/api/tasks/{body['id']}")
    assert res2.status_code == 200
    assert res2.json()["id"] == body["id"]


def test_api_idempotency_khong_tao_trung(client):
    key = "fe5ca11e-0001"
    a = client.post("/api/tasks", json={"kind": "echo", "idempotency_key": key}).json()
    b = client.post("/api/tasks", json={"kind": "echo", "idempotency_key": key}).json()
    assert a["id"] == b["id"]                             # frontend retry → không trùng


def test_api_kind_chua_co_handler_422(client):
    res = client.post("/api/tasks", json={"kind": "khong-ton-tai"})
    assert res.status_code == 422
    assert "handler" in res.json()["detail"]


def test_api_task_khong_ton_tai_404(client):
    assert client.get("/api/tasks/999999").status_code == 404
