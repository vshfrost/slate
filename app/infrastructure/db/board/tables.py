"""Таблиці борди: події, що slate сказав у канали, і їх доставка в зовнішній канал."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
)
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class BoardEventRow(Base):
    __tablename__ = "board_events"
    __table_args__ = (
        Index(
            "ix_board_events_notice_created",
            "created_at",
            postgresql_where=sql_text("notice IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    # Порядок подій: годинник у різних подій може збігатися.
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    title: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    image: Mapped[str | None] = mapped_column(Text)
    # Рядки кнопок: `[[{"text", "action", "args"}]]`.
    buttons: Mapped[list[Any]] = mapped_column(JSONB, server_default=sql_text("'[]'"))
    mention: Mapped[UUID | None]
    keyboard_button: Mapped[str | None] = mapped_column(Text)
    # Картка пошуку для Telegram: `[{"kind", "text", "buttons": [{"text", "action", "args", "primary"}]}]`.
    card: Mapped[list[Any] | None] = mapped_column(JSONB(none_as_null=True))
    # Серії події: `{"season", "episodes", "release", "poster"}`; `None` — подія не про серії.
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # Вид і id пошуку чи запису, за якими борда покаже дані.
    subject_kind: Mapped[str | None] = mapped_column(String(16))
    subject_id: Mapped[str | None] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(server_default=sql_text("1"))
    # Вид сповіщення дзвіночка; `None` — подія лише для чату. Прочитане спільне для всіх.
    notice: Mapped[str | None] = mapped_column(String(16))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Чим закрито питання сповіщення; `None` — ще відкрите.
    resolved: Mapped[str | None] = mapped_column(Text)


class BoardDeliveryRow(Base):
    """Що дійшло до зовнішнього каналу: його повідомлення й версія події, яку він має."""

    __tablename__ = "board_deliveries"

    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("board_events.id", ondelete="CASCADE"), primary_key=True
    )
    channel: Mapped[str] = mapped_column(String(16), primary_key=True)
    sent_id: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(server_default=sql_text("0"))
