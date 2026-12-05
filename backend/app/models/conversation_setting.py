from sqlalchemy import Boolean, ForeignKey, Integer, REAL, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ConversationSetting(Base):
    __tablename__ = "conversation_settings"

    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), nullable=False)
    system_prompt: Mapped[str | None] = mapped_column(Text)
    temperature: Mapped[float] = mapped_column(REAL, nullable=False, server_default=text("0.7"))
    history_limit: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("8"))
    use_memory: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))
    use_documents: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))

    conversation = relationship("Conversation", back_populates="settings")
    model = relationship("AiModel")
