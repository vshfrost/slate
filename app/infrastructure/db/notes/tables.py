"""Нотатки тайтлів: одна на тайтл, ключ — ключ запису стіни (`work:<id>` чи `name:<назва>`)."""

from datetime import datetime

from sqlalchemy import DateTime, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class TitleNoteRow(Base):
    __tablename__ = "title_notes"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    note: Mapped[str] = mapped_column(Text)
    # Росте з кожною правкою; правка зі старою ревізією відхиляється.
    revision: Mapped[int] = mapped_column(server_default=text("1"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
