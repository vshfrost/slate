"""Таблиці листа очікування."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class WaitlistRow(Base):
    __tablename__ = "waitlist"
    __table_args__ = (
        # NULL-сезон фільму теж унікальний.
        UniqueConstraint(
            "kind",
            "tmdb_id",
            "season",
            name="uq_waitlist_work",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(5))
    tmdb_id: Mapped[int]
    season: Mapped[int | None]
    ua: Mapped[str] = mapped_column(Text)
    en: Mapped[str] = mapped_column(Text)
    year: Mapped[int | None]
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    notified: Mapped[list[int] | None] = mapped_column(JSONB(none_as_null=True))
    qualities: Mapped[dict[str, list[int]]] = mapped_column(JSONB, server_default="{}")
    # Пошук, що зараз перевіряє тайтл; NULL — перевірки нема.
    checking: Mapped[UUID | None]
    offer: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # NULL — записано до появи авторів.
    user_id: Mapped[UUID | None]
    poster: Mapped[str | None] = mapped_column(Text)
    # Умови очікування запису: `resolutions`, `ranges`, `sources`, `languages`, `auto_add`.
    conditions: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Лічильник правок умов і сезону: правка зі старою версією — конфлікт.
    version: Mapped[int] = mapped_column(server_default="0")
    # Коли остання перевірка завершилась; NULL — запис ще не перевіряли.
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Чому остання перевірка не вдалася; порожньо — вдалася.
    check_error: Mapped[str] = mapped_column(Text, server_default="")
    # Автододавання: `state`, `method`, `quality`, `others`, `error`, `refused`; NULL — ще нічого не додавали.
    auto: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))


class WaitlistAddedRow(Base):
    """Твір, який додано з листа очікування: на стіні це значок, що лишається, коли запис зник."""

    __tablename__ = "waitlist_added"

    kind: Mapped[str] = mapped_column(String(5), primary_key=True)
    tmdb_id: Mapped[int] = mapped_column(primary_key=True)
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
