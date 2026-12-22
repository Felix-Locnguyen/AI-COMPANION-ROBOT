"""Fixture cho test memory (GĐ4 T4.1) — database RIÊNG `AI-COMPANION-ROBOT_mcp_test`,
không đụng DB thật (dữ liệu `memories`_prod giữ nguyên — T4.2).
Cần env `DATABASE_URL` (source backend/.env) hoặc `TEST_DATABASE_URL`.
"""
import os

import psycopg
import psycopg.sql
import pytest

from memory_store import normalize_url

USERS_DDL = "CREATE TABLE users (id bigserial PRIMARY KEY)"

MEMORIES_DDL = """
CREATE TABLE memories (
    id bigserial PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('fact','preference','procedure')),
    content text NOT NULL,
    confidence double precision NOT NULL DEFAULT 1,
    source text NOT NULL DEFAULT 'rules',
    expires_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
)
"""


def _test_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        return normalize_url(url)
    base = os.environ.get("DATABASE_URL", "")
    if not base:
        raise RuntimeError(
            "Test memory cần DATABASE_URL (source backend/.env) "
            "hoặc TEST_DATABASE_URL."
        )
    return normalize_url(base.rsplit("/", 1)[0] + "/AI-COMPANION-ROBOT_mcp_test")


def _ensure_database(url: str) -> None:
    """Tạo database test nếu chưa có (kết nối tới db `postgres` để tạo)."""
    name = url.rsplit("/", 1)[-1].split("?")[0]
    with psycopg.connect(url.rsplit("/", 1)[0] + "/postgres",
                         autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (name,)
        ).fetchone()
        if not exists:
            conn.execute(psycopg.sql.SQL("CREATE DATABASE {}").format(
                psycopg.sql.Identifier(name)))


@pytest.fixture()
def mem_env(monkeypatch):
    """Schema sạch (users + memories) + 1 user; trỏ env về DB test. Trả user_id."""
    url = _test_url()
    _ensure_database(url)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS memories")
        conn.execute("DROP TABLE IF EXISTS users")
        conn.execute(USERS_DDL)
        conn.execute(MEMORIES_DDL)
        user_id = conn.execute(
            "INSERT INTO users DEFAULT VALUES RETURNING id"
        ).fetchone()[0]
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.delenv("MEMORY_USER_ID", raising=False)
    yield user_id
