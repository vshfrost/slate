"""Чи серіал неповний: за назвою релізу, категорією Prowlarr і файлами торента (чиста функція).

Кількість серій сезону з TMDB приходить параметром: сам домен нікуди не ходить.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

type SeriesStatus = Literal["not_series", "complete", "incomplete", "unknown"]

NOT_SERIES: SeriesStatus = "not_series"
COMPLETE: SeriesStatus = "complete"
INCOMPLETE: SeriesStatus = "incomplete"
UNKNOWN: SeriesStatus = "unknown"


@dataclass(frozen=True, slots=True)
class SeriesInfo:
    is_series: bool
    have: int | None  # скільки серій є
    total: int | None  # скільки має бути (None — невідомо)
    status: SeriesStatus


def analyze_series(
    title: str,
    category: int | None,
    files: Sequence[str],
    episode_count: Callable[[str, int], int | None] | None = None,
    search_name: str = "",
) -> SeriesInfo:
    return SeriesInfo(True, 0, 0, COMPLETE)
