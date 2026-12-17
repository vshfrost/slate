"""Таблиця повідомлень власного бота: їхній поточний вигляд і дані кнопок."""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class ChatMessageRow(Base):
    __tablename__ = "chat_messages"

    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    state: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # callback_data кнопки → її дані; правки лише додають.
    buttons: Mapped[dict[str, Any]] = mapped_column(JSONB)
