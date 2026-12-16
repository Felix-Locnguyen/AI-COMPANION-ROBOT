"""WP-08 — MemoryStore: CRUD + dedupe (chưa vector — theo plan)."""
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Memory
from app.services.memory import sensitive

logger = logging.getLogger("app.memory")


def add_memory(db: Session, user_id: int, kind: str, content: str,
               source: str = "rules", confidence: float = 1.0) -> Memory | None:
    """Thêm memory; dedupe (cùng kind+content → None); sensitive → None + log."""
    content = (content or "").strip()[:500]
    if not content or kind not in ("fact", "preference", "procedure"):
        return None
    reason = sensitive.is_sensitive(content)
    if reason:
        logger.info("bỏ memory nhạy cảm (%s): %.60s", reason, content)
        return None
    exists = db.scalar(select(Memory).where(
        Memory.user_id == user_id, Memory.kind == kind, Memory.content == content,
    ))
    if exists is not None:
        return None
    row = Memory(user_id=user_id, kind=kind, content=content,
                 source=source, confidence=confidence)
    db.add(row)
    db.commit()
    return row


def list_memories(db: Session, user_id: int, kind: str | None = None,
                  limit: int = 50) -> list[Memory]:
    stmt = select(Memory).where(Memory.user_id == user_id)
    if kind:
        stmt = stmt.where(Memory.kind == kind)
    stmt = stmt.order_by(Memory.id.desc()).limit(limit)
    return list(db.scalars(stmt).all())


def delete_memory(db: Session, user_id: int, memory_id: int) -> bool:
    row = db.scalar(select(Memory).where(
        Memory.id == memory_id, Memory.user_id == user_id,
    ))
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True
