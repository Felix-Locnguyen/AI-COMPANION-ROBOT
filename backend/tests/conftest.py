import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.seed import seed_all
from app.db.session import get_db
from app.main import app
from app.models import Base
from app.services.providers import factory
from app.services.providers.base import AIProvider, AIResult


def _test_database_url() -> str:
    """Đổi tên database trong DATABASE_URL → AI-COMPANION-ROBOT_test."""
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        return url
    return get_settings().database_url.rsplit("/", 1)[0] + "/AI-COMPANION-ROBOT_test"


@pytest.fixture(scope="session")
def test_engine():
    engine = create_engine(_test_database_url())
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def db(test_engine):
    """Schema sạch + seed dữ liệu mặc định cho mỗi test."""
    Base.metadata.drop_all(test_engine)
    Base.metadata.create_all(test_engine)
    session = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)()
    seed_all(session)
    yield session
    session.close()


@pytest.fixture()
def client(db, test_engine, monkeypatch):
    def override_get_db():
        yield db
    app.dependency_overrides[get_db] = override_get_db
    # Endpoint /api/chat/stream tự mở SessionLocal (FastAPI đóng Depends get_db
    # TRƯỚC khi body stream được gửi) → trỏ sessionmaker của endpoint về test DB.
    from app.api import chat as chat_api
    monkeypatch.setattr(
        chat_api, "SessionLocal",
        sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False),
    )
    # Tắt job worker trong test (WP-05) — test gọi run_once() trực tiếp,
    # không muốn vòng lặp claim tranh job trong lúc assert.
    from app.core.config import get_settings as _gs
    monkeypatch.setattr(_gs(), "jobs_worker_enabled", False)
    # Tắt trigger scheduler trong test (WP-09) — test gọi tick() trực tiếp.
    monkeypatch.setattr(_gs(), "trigger_scheduler_enabled", False)
    # Tắt probe Mika lúc boot (WP-07) — TestClient tạo per-test, probe phone
    # thật sẽ làm chậm/treo suite.
    monkeypatch.setattr(_gs(), "mika_startup_probe", False)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


class FakeProvider(AIProvider):
    """Provider giả: ghi nhận từng lần gọi, trả kết quả dựng sẵn hoặc ném lỗi."""

    def __init__(self, reply="Xin chào!", post_expression="happy", error=None):
        self.reply = reply
        self.post_expression = post_expression
        self.error = error
        self.calls = []

    async def generate(self, model, system_prompt, history, temperature,
                       tools=None, execute_tool=None):
        self.calls.append({
            "model": model,
            "system_prompt": system_prompt,
            "history": history,
            "temperature": temperature,
            "tools": tools,
            "execute_tool": execute_tool,
        })
        if self.error is not None:
            raise self.error
        return AIResult(reply=self.reply, post_expression=self.post_expression,
                        input_tokens=10, output_tokens=5)


@pytest.fixture()
def fake_ai(monkeypatch):
    fake = FakeProvider()

    def _get_provider(name, api_key=None):       # ghi lại tên + key đã resolve
        fake.last_provider_name = name
        fake.last_api_key = api_key
        return fake

    monkeypatch.setattr(factory, "get_provider", _get_provider)
    return fake
