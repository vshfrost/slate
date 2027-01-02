"""Вибір роздачі листа очікування за умовами запису: що підходить і яка з підхожих краща (чисті функції).

Між категоріями умов мають виконуватися всі, усередині категорії досить одного збігу. Порядок спільний з бордою:
[`domain.releases.version_order`](../releases/version_order.py).
"""

from collections.abc import Sequence
from dataclasses import dataclass

from domain.releases.version_order import Version, language_key, quality_key
from domain.waitlist.conditions import Conditions


@dataclass(frozen=True, slots=True)
class Release:
    """Роздача в термінах умов: значення з переліків `conditions`, мови — короткі коди доріжок файлу."""

    resolution: str
    range: str
    source: str
    languages: tuple[str, ...]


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


def version_of(release: Release) -> Version:
    """Роздача в термінах спільного порядку версій."""
    return Version(release.resolution, release.range, release.source, release.languages)


def preference(conditions: Conditions, release: Release) -> tuple[int, ...]:
    """Ключ порядку: що більший, то краща роздача. Якість, а за її рівності — мова за умовами запису."""
    version = version_of(release)
    return (*quality_key(version), *language_key(version, conditions.languages))


def best(conditions: Conditions, releases: Sequence[Release]) -> int | None:
    """Місце найкращої з тих, що підходять; `None` — не підходить жодна. За повної нічиєї — перша."""
    suited = [i for i, release in enumerate(releases) if fits(conditions, release)]
    return max(suited, key=lambda i: preference(conditions, releases[i]), default=None)
