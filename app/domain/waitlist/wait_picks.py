"""Лист очікування: чи краща знайдена якість за надіслану, окремо для кожної мови (чиста функція, без мережі й запису).

Що брати для мови, вирішує пошук (`application/search/replies.py`); тут лише порівняння якості й сезон серіалу.
"""

from collections.abc import Mapping, Sequence

from domain.releases.seasons import season_of
from domain.releases.stream_title import SEASON_RANGE

# (1 — звичайна роздача, 0 — екранка; роздільність; HDR; джерело): що більше, то якісніше.
type Quality = tuple[int, int, int, int]

# Старий ключ `notified` — `quality_key` без сідерів і розміру: [звичайна, перше, роздільність, третє, укр. озвучка];
# `перше` й `третє` — HDR і джерело (у режимі `bitrate` навпаки). Ключ до екранок не мав першого елемента.
_LEGACY_LENGTH = 5
_BEFORE_SCREENERS = _LEGACY_LENGTH - 1  # довжина ключа до появи екранок


def in_season(title: str, season: int | None) -> bool:
    """Фільм (`season=None`) — підходить будь-яка роздача; серіал — лише з потрібним сезоном (пакет S01–S03 підходить кожному)."""
    if season is None:
        return True
    match = SEASON_RANGE.search(title)
    if match:
        first, last = int(match[1] or match[3]), int(match[2] or match[4])
        if last > first:
            return first <= season <= last
    return season_of(title) == season


def quality_of(rank: tuple[int, int, int], *, screener: bool) -> Quality:
    """Якість ▶️ мови з порядку якості пошуку (`quality_rank`): екранка завжди нижча за звичайну роздачу."""
    resolution, hdr, source = rank
    return (0 if screener else 1, resolution, hdr, source)


def legacy_quality(notified: Sequence[int], prefer: str) -> Quality | None:
    """Якість зі старого ключа `notified` (один на весь тайтл, без мови); `None` — ключ не читається."""
    if len(notified) == _BEFORE_SCREENERS:
        notified = [1, *notified]
    if len(notified) != _LEGACY_LENGTH:
        return None
    flag, first, resolution, third, _ = notified
    hdr, source = (third, first) if prefer == "bitrate" else (first, third)
    return (flag, resolution, hdr, source)


def improved(
    found: Mapping[str, Quality],
    saved: Mapping[str, tuple[int, ...]],
    legacy: Quality | None = None,
) -> list[str]:
    """Мови, чия знайдена якість строго краща за надіслану (у порядку `found`).

    Мова без надісланої якості порівнюється зі старим ключем `legacy`, а без нього — завжди нова.
    """
    better = []
    for language, quality in found.items():
        was = saved.get(language, legacy)
        if was is None or quality > was:
            better.append(language)
    return better
