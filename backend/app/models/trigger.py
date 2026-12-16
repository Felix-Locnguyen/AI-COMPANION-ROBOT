from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    JSON,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Trigger(Base):
    """WP-09 — lịch/điều kiện (port pattern từ Mika core/trigger).
    MVP: kind=schedule (daily hour:minute, giờ local); condition để phase sau."""

    __tablename__ = "triggers"
    __table_args__ = (
        CheckConstraint("kind IN ('schedule','condition')", name="ck_triggers_kind"),
        Index("ix_triggers_enabled_next_at", "enabled", "next_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False, server_default="schedule")
    name: Mapped[str] = mapped_column(Text, nullable=False)      # nhãn hiển thị
    spec: Mapped[dict] = mapped_column(JSON, nullable=False)     # {hour, minute}
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    next_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False,
    )
