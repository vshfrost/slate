"""Таблиця запитань без відповіді."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class QuestionRow(Base):
    __tablename__ = "questions"

    # Id повідомлення із запитанням у каналі чату.
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[UUID]
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    view_id: Mapped[UUID | None]  # лише в запитанні про нотатку
