from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Identity,
    Index,
    Integer,
    JSON,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

# WP-05 — trạng thái job (port pattern từ Mika core/run/Outbox.kt):
#   pending → claimed → running → succeeded
#                           ├→ failed (retry ≤ max_attempts) → pending … → dead
#                           └→ uncertain (đã gửi ra ngoài nhưng chưa xác nhận — WP-07)
JOB_STATUSES = (
    "pending", "claimed", "running", "succeeded",
    "failed", "uncertain", "dead",
)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','claimed','running','succeeded',"
            "'failed','uncertain','dead')",
            name="ck_jobs_status",
        ),
        Index("ix_jobs_status_next_at", "status", "next_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'pending'")
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("3"))
    # Chống tạo trùng khi frontend retry (AC WP-05) — NULL thì không áp dụng (PG cho nhiều NULL)
    idempotency_key: Mapped[str | None] = mapped_column(Text, unique=True)
    progress: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    result: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    # next_at: thời điểm được phép claim (retry backoff / lịch tương lai)
    next_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False,
    )
