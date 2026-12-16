"""Оновлення неповного серіалу: мітки в назві роздачі, серії за файлами, мертва роздача (чисті функції)."""

import re
from collections.abc import Sequence
from datetime import datetime, timedelta

from domain.releases.library import StrmEntry

DEAD_MARK = "❗ (мертва роздача) "
DEAD_AFTER = timedelta(days=30)  # без змін → ❗
DELETE_AFTER = timedelta(days=30)  # з ❗ без змін → роздачу видаляємо
_NEW_MARK = re.compile(r"^(?:🆕 \+\d+ · )+")


def plain_title(title: str) -> str:
    """Назва без «❗» і «🆕 +N · »."""
    return _NEW_MARK.sub("", title.removeprefix(DEAD_MARK))


def marked_title(title: str, *, fresh: int, dead: bool) -> str:
    """Мітки завжди замінюються, а не додаються; «❗» — попереду."""
    new = f"🆕 +{fresh} · " if fresh > 0 else ""
    return f"{DEAD_MARK if dead else ''}{new}{plain_title(title)}"


def episodes_of(entries: Sequence[StrmEntry]) -> dict[str, int]:
    """Серія (шлях її `.strm`) → id файлу торента. Шлях не міняється при заміні роздачі."""
    return {"/".join(entry.path): entry.file_id for entry in entries}


def seasons_of(entries: Sequence[StrmEntry]) -> set[int]:
    """Номери сезонів за теками `Season NN`."""
    return {int(entry.path[-2].removeprefix("Season ")) for entry in entries}


def season_entries(entries: Sequence[StrmEntry], season: int) -> list[StrmEntry]:
    """Серії сезону; коли файли названо іншим сезоном — усі."""
    folder = f"Season {season:02d}"
    return [e for e in entries if e.path[-2] == folder] or list(entries)


def dead_since(
    changed_at: datetime, dead_at: datetime | None, now: datetime
) -> datetime | None:
    """Коли поставлено «❗»; `None` — роздача ще жива."""
    if dead_at is not None:
        return dead_at
    return now if now - changed_at >= DEAD_AFTER else None


def to_delete(dead_at: datetime | None, now: datetime) -> bool:
    return dead_at is not None and now - dead_at >= DELETE_AFTER
