"""Прочитані доріжки файлів роздач: за hash роздачі, без очищення."""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class ReleaseFileRow(Base):
    __tablename__ = "release_files"

    info_hash: Mapped[str] = mapped_column(primary_key=True)
    # Факти файлу (`facts_to_json`) і `slowness` — причини повільності стріму.
    file: Mapped[dict[str, Any]] = mapped_column(JSONB)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
