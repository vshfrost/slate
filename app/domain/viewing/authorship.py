"""Хто додав переглянуте (чисті функції).

Подія Jellyfin не несе хешу роздачі, тож запис `views` впізнається за назвою, роком і сезоном із його
назви «UA / EN · S01 · 2021 · якість» (`domain/releases/stream_title.py`).
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from domain.identity.ids import UserId

_SEASONS = re.compile(r"S(\d{2})(?:–S(\d{2}))?")
_YEAR = re.compile(r"\d{4}")
_YEAR_IN_NAME = re.compile(r"\s*\((\d{4})\)$")  # старі записи: «Назва (2016)»
_APOSTROPHE = "ʼ"  # для Unicode це літера, на відміну від «'» і «’»


@dataclass(frozen=True, slots=True, kw_only=True)
class Addition:
    """Хтось поставив роздачу на стрім чи скачування."""

    user_id: UserId
    title: str
    series: bool  # роздача серіалу
    added_at: datetime
    work_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class _Named:
    addition: Addition
    names: frozenset[str]
    year: int | None
    seasons: range  # порожній — сезон у назві не названо


def author(
    additions: Sequence[Addition], *, title: str, year: int | None, season: int | None
) -> UserId | None:
    """Хто останнім додав переглянуте; `None` — невідомо."""
    found = matching_addition(additions, title=title, year=year, season=season)
    return None if found is None else found.user_id


def matching_addition(
    additions: Sequence[Addition], *, title: str, year: int | None, season: int | None
) -> Addition | None:
    """Останнє додавання переглянутого; `None` — невідомо.

    `additions` — лише зроблені до перегляду. `season` `None` — фільм, і `year` — його рік.
    Для серіалу `year` — рік серії: серіал почався не пізніше, з однойменних береться найближчий.
    """
    wanted = plain_name(title)
    found = [n for n in map(_read, additions) if wanted and wanted in n.names]
    if season is None:
        found = [n for n in found if not n.seasons and not n.addition.series]
    else:
        found = [
            n
            for n in found
            if season in n.seasons or (n.addition.series and not n.seasons)
        ]
    years = {n.year for n in found if n.year is not None}
    if year is not None and years:
        fitting = {y for y in years if (y == year if season is None else y <= year)}
        if not fitting:
            return None
        found = [n for n in found if n.year == max(fitting)]
    elif len(years) > 1:
        return None
    elif year is not None and season is None:
        return None  # у роздачі нема року: це може бути однойменний фільм
    if not found:
        return None
    return max(found, key=lambda n: n.addition.added_at).addition


def names_season(title: str, season: int) -> bool:
    """Назва роздачі серіалу охоплює цей сезон; сезон не названо — може охоплювати."""
    _, _, seasons = _parse(title)
    return not seasons or season in seasons


def _read(addition: Addition) -> _Named:
    names, year, seasons = _parse(addition.title)
    return _Named(addition, names, year, seasons)


def _parse(title: str) -> tuple[frozenset[str], int | None, range]:
    head, *parts = title.split(" · ")
    year = next((int(p) for p in parts if _YEAR.fullmatch(p)), None)
    if year is None and (named := _YEAR_IN_NAME.search(head)):
        year, head = int(named[1]), head[: named.start()]
    seasons = range(0)
    for part in parts:
        if match := _SEASONS.fullmatch(part):
            seasons = range(int(match[1]), int(match[2] or match[1]) + 1)
    names = frozenset(plain_name(name) for name in head.split(" / "))
    return names, year, seasons


def plain_name(name: str) -> str:
    """Лише літери й цифри: Jellyfin і назва теки різняться розділовими знаками."""
    text = unicodedata.normalize("NFC", name).casefold().replace(_APOSTROPHE, "")
    return "".join(c for c in text if c.isalnum())
