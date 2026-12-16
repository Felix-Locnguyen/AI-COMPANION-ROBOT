"""WP-09 — trigger/schedule: next_daily_run · claim · tick → job · API."""
from datetime import datetime, timedelta

from sqlalchemy import select

from app.db.seed import get_default_user
from app.models import Job, Trigger
from app.services.triggers import scheduler


def _now():
    return datetime.now().astimezone()


# ---------- next_daily_run ----------

def test_next_daily_run_sang_ngay_hom_sau():
    now = datetime(2026, 6, 1, 9, 0, tzinfo=_now().tzinfo)
    nxt = scheduler.next_daily_run(8, 0, now)
    assert (nxt.day, nxt.hour, nxt.minute) == (2, 8, 0)      # đã 9h → 8h ngày mai


def test_next_daily_run_cong_trong_ngay():
    now = datetime(2026, 6, 1, 7, 0, tzinfo=_now().tzinfo)
    nxt = scheduler.next_daily_run(8, 30, now)
    assert (nxt.day, nxt.hour, nxt.minute) == (1, 8, 30)     # còn sớm → trong ngày


def test_next_daily_run_dung_mui_gio_hien_tai():
    now = _now().replace(hour=8, minute=0, second=0, microsecond=0)
    nxt = scheduler.next_daily_run(8, 0, now)                # đúng giờ hiện tại → ngày mai
    assert nxt > now and nxt.hour == 8


# ---------- create + claim ----------

def test_create_va_claim_fire_mot_lan(db):
    user = get_default_user(db)
    trig = scheduler.create_schedule(db, user.id, "nhắc uống thuốc", 8, 0)
    assert trig.enabled is True and trig.next_at > _now()

    # đẩy next_at về quá khứ để "đến hạn"
    trig.next_at = _now() - timedelta(seconds=5)
    db.commit()

    fired = scheduler.claim_due(db)
    assert len(fired) == 1 and fired[0].id == trig.id
    db.refresh(trig)
    assert trig.last_run_at is not None
    assert trig.next_at > _now()                         # đã đẩy lên lần kế tiếp

    # tick lần 2 → KHÔNG fire lại (AC không chạy trùng)
    assert scheduler.claim_due(db) == []


def test_trigger_disabled_khong_fire(db):
    user = get_default_user(db)
    trig = scheduler.create_schedule(db, user.id, "tắt rồi", 8, 0)
    trig.next_at = _now() - timedelta(seconds=5)
    trig.enabled = False
    db.commit()
    assert scheduler.claim_due(db) == []


def test_tick_tao_job_voi_idempotency(db):
    user = get_default_user(db)
    trig = scheduler.create_schedule(db, user.id, "báo thức", 7, 30)
    trig.next_at = _now() - timedelta(seconds=5)
    db.commit()

    assert scheduler.tick(db) == 1
    job = db.scalar(select(Job).where(Job.kind == "trigger_run"))
    assert job is not None
    assert job.payload["name"] == "báo thức"
    assert job.idempotency_key.startswith(f"trigger-{trig.id}-")
    assert job.max_attempts == 1
    # tick nữa → không tạo job trùng
    trig2 = db.scalar(select(Trigger).where(Trigger.id == trig.id))
    assert trig2.next_at > _now()
    assert scheduler.tick(db) == 0


def test_handler_trigger_chay(db, monkeypatch, test_engine):
    import asyncio
    from sqlalchemy.orm import sessionmaker
    from app.services.jobs import worker

    sm = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr("app.services.jobs.worker.SessionLocal", sm)
    from app.services.jobs import outbox
    job, _ = outbox.enqueue(db, "trigger_run",
                            {"trigger_id": 1, "name": "x", "text": "x"},
                            max_attempts=1)
    assert asyncio.run(worker.run_once()) is True
    db.refresh(job)
    assert job.status == "succeeded"
    assert "fired_at" in job.result


# ---------- API ----------

def test_api_trigger_crud(client, db):
    res = client.post("/api/triggers",
                      json={"name": "nhắc 8h", "hour": 8, "minute": 0})
    assert res.status_code == 201
    body = res.json()
    assert body["kind"] == "schedule" and body["enabled"] is True
    assert body["next_at"] is not None

    rows = client.get("/api/triggers").json()
    assert any(r["id"] == body["id"] for r in rows)

    assert client.delete(f"/api/triggers/{body['id']}").status_code == 204
    assert client.delete(f"/api/triggers/{body['id']}").status_code == 404


def test_api_trigger_validation(client):
    assert client.post("/api/triggers",
                       json={"name": "x", "hour": 24, "minute": 0}).status_code == 422
    assert client.post("/api/triggers",
                       json={"name": "x", "hour": 8, "minute": 60}).status_code == 422
    assert client.post("/api/triggers",
                       json={"kind": "condition", "name": "x",
                             "hour": 8, "minute": 0}).status_code == 422
