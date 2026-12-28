"""Вибір роздачі листа очікування за умовами запису: що підходить і яка з підхожих краща (чисті функції).

Між категоріями умов мають виконуватися всі, усередині категорії досить одного збігу. Порядок якості:
звичайна версія над екранкою, далі роздільність, динамічний діапазон, джерело, і лише потім пріоритет мов.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from domain.waitlist.conditions import Conditions


@dataclass(frozen=True, slots=True)
class Release:
    """Роздача в термінах умов: значення з переліків `conditions`, мови — короткі коди доріжок файлу."""

    resolution: str
    range: str
    source: str
    languages: tuple[str, ...]


# Роздільність, діапазон і джерело — за зростанням якості. Джерела так само, як у порядку пошуку: Remux, далі WEB-DL, далі BDRip.
_RESOLUTION = {"720p": 1, "1080p": 2, "4K": 3}
_RANGE = {"SDR": 0, "HDR": 1, "Dolby Vision": 2}
_SOURCE = {"cam": 0, "bluray": 0, "web-dl": 1, "remux": 2}
_CAM = "cam"
_NO_LANGUAGE = 1_000


def fits_screen(conditions: Conditions, release: Release) -> bool:
    """Роздільність, діапазон і джерело підходять; мови ще невідомі (файл не читали)."""
    return (
        release.resolution in conditions.resolutions
        and release.range in conditions.ranges
        and release.source in conditions.sources
    )


def fits(conditions: Conditions, release: Release) -> bool:
    """Роздача відповідає кожній категорії умов (у категорії досить одного збігу)."""
    return fits_screen(conditions, release) and any(
        language in conditions.languages for language in release.languages
    )


def preference(conditions: Conditions, release: Release) -> tuple[int, ...]:
    """Ключ порядку: що більший, то краща роздача.

    Звичайна версія над екранкою, далі роздільність, діапазон, джерело; мова вирішує лише за рівної якості:
    раніша в умовах запису перемагає.
    """
    priority = min(
        (
            conditions.languages.index(language)
            for language in release.languages
            if language in conditions.languages
        ),
        default=_NO_LANGUAGE,
    )
    return (
        0 if release.source == _CAM else 1,
        _RESOLUTION.get(release.resolution, 0),
        _RANGE.get(release.range, 0),
        _SOURCE.get(release.source, 0),
        -priority,
    )


def best(conditions: Conditions, releases: Sequence[Release]) -> int | None:
    """Місце найкращої з тих, що підходять; `None` — не підходить жодна. За повної нічиєї — перша."""
    suited = [i for i, release in enumerate(releases) if fits(conditions, release)]
    return max(suited, key=lambda i: preference(conditions, releases[i]), default=None)
