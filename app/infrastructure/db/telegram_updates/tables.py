"""Таблиця позиції в getUpdates: по рядку на бота."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class TelegramOffsetRow(Base):
    __tablename__ = "telegram_offsets"

    # Числовий id бота (не секрет): в іншого бота своя нумерація оновлень.
    bot_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    next_update_id: Mapped[int] = mapped_column(BigInteger)
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
