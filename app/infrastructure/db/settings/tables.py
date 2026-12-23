"""Таблиця налаштувань пошуку й перегляду: ключ → значення."""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class SettingRow(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    # NULL — перенесено зі slate.env, людина не змінювала.
    changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
