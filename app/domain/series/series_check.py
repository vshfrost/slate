"""Чи серіал неповний: за назвою релізу, категорією Prowlarr і файлами торента (чиста функція).

Кількість серій сезону з каталогу приходить параметром: сам домен нікуди не ходить.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from domain.releases.seasons import season_of, title_episodes

type SeriesStatus = Literal["not_series", "complete", "incomplete", "unknown"]

NOT_SERIES: SeriesStatus = "not_series"
COMPLETE: SeriesStatus = "complete"
INCOMPLETE: SeriesStatus = "incomplete"
UNKNOWN: SeriesStatus = "unknown"

_VIDEO_EXT = (".mkv", ".mp4", ".avi", ".m4v", ".mov", ".wmv", ".ts", ".m2ts")
_SXXEXX = re.compile(r"S\d+\s*E\d+", re.IGNORECASE)
_NOT_EPISODE = re.compile(r"sample|trailer", re.IGNORECASE)
_NAME_END = re.compile(
    r"\s/\s|[(\[]|\b(?:19|20)\d{2}\b|\bS\d{1,2}(?!\d)|(?:сезон|season)",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class SeriesInfo:
    is_series: bool
    have: int | None  # скільки серій є
    total: int | None  # скільки має бути (None — невідомо)
    status: SeriesStatus


def _clean_title(title: str) -> str:
    """Назва твору з назви роздачі: до першого « / », дужки, року чи маркера сезону/серій.

    Порожньо, якщо роздача починається з такого маркера («S1E1-5 - 2026 …», як у Kinozal).
    """
    return _NAME_END.split(title, maxsplit=1)[0].strip(" .-_,")


def _video_files(files: Sequence[str]) -> list[str]:
    return [
        f
        for f in files
        if f.lower().endswith(_VIDEO_EXT) and not _NOT_EPISODE.search(f)
    ]


def _is_series(
    category: int | None, parsed: tuple[int, int] | None, videos: Sequence[str]
) -> bool:
    if parsed:
        return True
    if category is not None and 5000 <= category < 6000:  # noqa: PLR2004
        return True
    if category is not None and 2000 <= category < 3000:  # noqa: PLR2004
        return False
    return sum(1 for f in videos if _SXXEXX.search(f)) >= 2  # noqa: PLR2004


def analyze_series(
    title: str,
    category: int | None,
    files: Sequence[str],
    episode_count: Callable[[str, int], int | None] | None = None,
    search_name: str = "",
) -> SeriesInfo:
    """Серіал чи ні, скільки серій є і скільки має бути.

    category — категорія Prowlarr (2xxx фільми, 5xxx серіали) або None; files — імена файлів торента.
    `episode_count(назва, сезон)` — кількість серій сезону з каталогу (адаптер — окремо), None — невідомо.
    «Невідомо» (UNKNOWN), а не «неповний», якщо загальної кількості немає ні в назві, ні від каталогу.
    Каталог питаємо за назвою твору з назви роздачі, а коли її там нема — за search_name.
    """
    videos = _video_files(files)
    parsed = title_episodes(title)
    if not _is_series(category, parsed, videos):
        return SeriesInfo(is_series=False, have=None, total=None, status=NOT_SERIES)

    total: int | None
    if parsed:
        have, total = parsed
    else:
        have = len(videos)
        name = _clean_title(title) or search_name.strip() or title.strip()
        total = episode_count(name, season_of(title)) if episode_count else None

    if total is None:
        return SeriesInfo(is_series=True, have=have, total=None, status=UNKNOWN)
    return SeriesInfo(
        is_series=True,
        have=have,
        total=total,
        status=COMPLETE if have >= total else INCOMPLETE,
    )
