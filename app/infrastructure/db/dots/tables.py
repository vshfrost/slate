"""Крапка на постері в Jellyfin: збережені оригінали й момент, відколи slate її ставить."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class PosterDotRow(Base):
    """Картинка предмета Jellyfin, яку slate замінив картинкою з крапкою; `original` вертається байт у байт."""

    __tablename__ = "poster_dots"

    item_id: Mapped[str] = mapped_column(Text, primary_key=True)
    image: Mapped[str] = mapped_column(String(16), primary_key=True, default="Primary")
    original: Mapped[bytes] = mapped_column(LargeBinary)
    original_type: Mapped[str] = mapped_column(String(64))
    dotted_sha: Mapped[str] = mapped_column(String(64))
    dotted_tag: Mapped[str | None] = mapped_column(Text)


class PosterDotStartRow(Base):
    """Один рядок: коли slate вперше звірив крапки. Тайтли, додані раніше, крапок не мають."""

    __tablename__ = "poster_dot_start"
    __table_args__ = (CheckConstraint("id = 1", name="single"),)

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
