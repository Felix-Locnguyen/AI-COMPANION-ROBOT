from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user','assistant','tool')", name="ck_messages_role"),
        CheckConstraint(
            "post_expression IN ('idle','happy','surprised')",
            name="ck_messages_post_expression",
        ),
        CheckConstraint("source IN ('ai','fallback')", name="ck_messages_source"),
        CheckConstraint(
            "input_source IN ('voice','text')", name="ck_messages_input_source"
        ),
        Index("ix_messages_conversation_id_id", "conversation_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    model_id: Mapped[int | None] = mapped_column(ForeignKey("models.id"))  # fallback thì để trống
    role: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    post_expression: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(Text)                       # 'ai' | 'fallback'
    input_source: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="text"                        # 'voice' | 'text'
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    conversation = relationship("Conversation", back_populates="messages")
