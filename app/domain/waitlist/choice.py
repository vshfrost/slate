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


def fits(conditions: Conditions, release: Release) -> bool:
    """Роздача відповідає кожній категорії умов (у категорії досить одного збігу)."""
    raise NotImplementedError


def preference(conditions: Conditions, release: Release) -> tuple[int, ...]:
    """Ключ порядку: що більший, то краща роздача."""
    raise NotImplementedError


def best(conditions: Conditions, releases: Sequence[Release]) -> int | None:
    """Місце найкращої з тих, що підходять; `None` — не підходить жодна."""
    raise NotImplementedError
