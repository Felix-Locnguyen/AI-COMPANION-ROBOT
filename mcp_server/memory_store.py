"""GĐ4 T4.1/T4.2 — MemoryStore: CRUD + dedupe (port từ
backend/app/services/memory/store.py sang psycopg — không ORM, mcp_server
độc lập, không import backend).

Dùng bảng `memories` sẵn có trong PostgreSQL — không migration, dữ liệu cũ
giữ nguyên (T4.2). Đọc env mỗi lần gọi (DATABASE_URL, MEMORY_USER_ID) để test
monkeypatch được.
"""
import contextlib
import logging
import os

import psycopg

from memory_sensitive import is_sensitive

logger = logging.getLogger("mcp.memory")

KINDS = ("fact", "preference", "procedure")


class MemoryStoreError(Exception):
    """Lỗi hạ tầng (env/DB) — tool bắt lại và trả JSON {ok:false, note}."""


def normalize_url(url: str) -> str:
    """postgresql+psycopg:// (dạng SQLAlchemy trong .env) → postgresql://."""
    scheme, sep, rest = url.partition("://")
    return scheme.split("+")[0] + sep + rest


def _connect() -> psycopg.Connection:
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise MemoryStoreError("Chưa cấu hình DATABASE_URL (source backend/.env).")
    url = normalize_url(url)
    try:
        return psycopg.connect(url)
    except Exception as e:
        raise MemoryStoreError(f"Không kết nối được PostgreSQL: {e}") from e


def resolve_user_id() -> int:
    """User duy nhất (single-user như Curb): env MEMORY_USER_ID, hoặc user đầu bảng."""
    env = os.getenv("MEMORY_USER_ID", "").strip()
    if env.isdigit():
        return int(env)
    with contextlib.closing(_connect()) as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM users ORDER BY id LIMIT 1")
        row = cur.fetchone()
    if row is None:
        raise MemoryStoreError("Bảng users rỗng — chưa seed user mặc định.")
    return row[0]


def add_memory(user_id: int, kind: str, content: str,
               source: str = "rules", confidence: float = 1.0) -> dict:
    """Thêm memory → {"ok": True, "status": "saved", id, kind, content} |
    {"ok": False, "status": "invalid"|"blocked"|"duplicate", "note"}.

    sensitive → blocked (log, không lưu) · trùng kind+content → duplicate.
    """
    content = (content or "").strip()[:500]
    if not content or kind not in KINDS:
        return {"ok": False, "status": "invalid",
                "note": f"kind phải là {'|'.join(KINDS)} và nội dung không rỗng."}
    reason = is_sensitive(content)
    if reason:
        logger.info("bỏ memory nhạy cảm (%s): %.60s", reason, content)
        return {"ok": False, "status": "blocked",
                "note": f"Chặn ({reason}) — thông tin nhạy cảm không được lưu."}
    with contextlib.closing(_connect()) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM memories WHERE user_id=%s AND kind=%s AND content=%s",
            (user_id, kind, content),
        )
        if cur.fetchone() is not None:
            return {"ok": False, "status": "duplicate",
                    "note": "Memory này đã có."}
        cur.execute(
            "INSERT INTO memories (user_id, kind, content, source, confidence) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (user_id, kind, content, source, confidence),
        )
        new_id = cur.fetchone()[0]
        conn.commit()
    return {"ok": True, "status": "saved", "id": new_id,
            "kind": kind, "content": content}


def list_memories(user_id: int, kind: str | None = None,
                  limit: int = 50) -> list[dict]:
    limit = max(1, min(int(limit or 50), 50))
    sql = ("SELECT id, kind, content, source, created_at FROM memories "
           "WHERE user_id=%s")
    params: list = [user_id]
    if kind:
        sql += " AND kind=%s"
        params.append(kind)
    sql += " ORDER BY id DESC LIMIT %s"
    params.append(limit)
    with contextlib.closing(_connect()) as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    return [
        {"id": r[0], "kind": r[1], "content": r[2], "source": r[3],
         "created_at": r[4].isoformat() if r[4] else None}
        for r in rows
    ]


def delete_memory(user_id: int, memory_id: int) -> bool:
    with contextlib.closing(_connect()) as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM memories WHERE id=%s AND user_id=%s",
                    (memory_id, user_id))
        deleted = cur.rowcount == 1
        conn.commit()
    return deleted
