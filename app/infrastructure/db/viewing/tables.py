"""Таблиці історії переглянутого й замірів швидкості."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text, false, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class ViewRow(Base):
    __tablename__ = "views"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(Text)
    quality: Mapped[str] = mapped_column(Text)
    tracker: Mapped[str] = mapped_column(Text)
    info_hash: Mapped[str] = mapped_column(String(64))
    watched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    downloaded: Mapped[bool] = mapped_column(server_default=false())
    size: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    note: Mapped[str] = mapped_column(Text, server_default=text("''"))
    series: Mapped[bool] = mapped_column(server_default=false())
    # NULL — невідомо: запис зроблено до появи цих полів, або файл не перевірявся.
    original_title: Mapped[str | None] = mapped_column(Text)
    release_size: Mapped[int | None] = mapped_column(BigInteger)
    seeders: Mapped[int | None]
    leechers: Mapped[int | None]
    advice: Mapped[str | None] = mapped_column(Text)
    check_verdict: Mapped[str | None] = mapped_column(Text)
    file: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Коди мов аудіо записів, перенесених зі старого агента (даних файлу в них нема).
    audio_languages: Mapped[list[str] | None] = mapped_column(JSONB(none_as_null=True))
    # NULL — невідомо: швидкість не виміряно, скачування ще йде чи це стрім, ремуксу ще нема.
    peak_mbps: Mapped[float | None]
    average_mbps: Mapped[float | None]
    download_seconds: Mapped[float | None]
    download_complete: Mapped[bool | None]
    remux_result: Mapped[str | None] = mapped_column(Text)
    # NULL — додавання без твору (старі записи).
    work_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("works.id", ondelete="SET NULL"), index=True
    )
    # Звідки додали: board чи telegram (у старих записах — і notificator). NULL — невідомо.
    channel: Mapped[str | None] = mapped_column(String(16))
    # Торент прибрано, а скачані файли лишились у Jellyfin: тайтл і далі «доступний».
    files_kept: Mapped[bool] = mapped_column(server_default=false())
    # Де лишились ці файли (шлях торента очима qBittorrent); порожньо — невідомо.
    kept_path: Mapped[str] = mapped_column(Text, server_default=text("''"))
    # Сезон стріму серіалу; NULL — фільм чи роздача з кількох сезонів.
    season: Mapped[int | None]
    # Стрім замінено новішим того самого фільму чи сезону; NULL — активний.
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Скачану версію замінено чи прибрано з телевізора; NULL — активна чи час невідомо.
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Коли картку тайтла відкрили на борді; NULL — ще ні. Спільне для всіх: людей у slate не розрізняють.
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Торент замінених стрімів ще в TorrServer: прибирання не вдалося, воно повторюється.
    cleanup_pending: Mapped[bool] = mapped_column(server_default=false())
    # Серії сезону роздачі; NULL — невідомо (не серіал чи запис до появи полів). `series_total` NULL — скільки
    # всього, невідомо. `update_url` — лінк на .torrent топіка без apikey; `watch_block` — чому його нема.
    series_season: Mapped[int | None]
    series_have: Mapped[int | None]
    series_total: Mapped[int | None]
    update_url: Mapped[str | None] = mapped_column(Text)
    watch_block: Mapped[str | None] = mapped_column(Text)


class NotePromptRow(Base):
    """Очікування нотатки прибраного каналу; не читається, таблицю не видаляємо."""

    __tablename__ = "note_prompts"

    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    view_id: Mapped[UUID]
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SpeedSampleRow(Base):
    __tablename__ = "speed_samples"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    tracker: Mapped[str] = mapped_column(Text, index=True)
    seeders: Mapped[int | None]
    leechers: Mapped[int | None]
    mbps: Mapped[float]
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
