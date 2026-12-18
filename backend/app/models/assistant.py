"""Area 5: assistant chats. Stored only for signed-in users who consented."""

import uuid

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk, pg_enum
from app.models.enums import Mode


class ChatSession(Base, UUIDPk, Timestamps):
    __tablename__ = "chat_session"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    mode: Mapped[Mode] = mapped_column(pg_enum(Mode), nullable=False)
    lang: Mapped[str] = mapped_column(String(2), nullable=False, default="en")
    title: Mapped[str | None] = mapped_column(Text)


class ChatMessage(Base, UUIDPk, Timestamps):
    __tablename__ = "chat_message"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chat_session.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list | None] = mapped_column(JSONB)
    flags: Mapped[dict | None] = mapped_column(JSONB)
