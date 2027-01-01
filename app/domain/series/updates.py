"""Оновлення неповного серіалу: мітки в назві роздачі, серії за файлами, мертва роздача (чисті функції)."""

import re
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta

from domain.releases.library import StrmEntry, strm_episode

DEAD_MARK = "❗ (мертва роздача) "
DEAD_AFTER = timedelta(days=30)  # без змін → ❗ і питання; роздача не видаляється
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


def episode_numbers(entries: Iterable[StrmEntry]) -> tuple[int, ...]:
    """Номери серій за зростанням, без повторів; запис без номера в імені пропускається."""
    found = (strm_episode(entry.path) for entry in entries)
    return tuple(sorted({number for season, number in filter(None, found)}))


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
