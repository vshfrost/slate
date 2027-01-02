"""Єдиний порядок версій для борди й автопошуку: спершу якість, потім мова (чисті функції)."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Version:
    """Версія в термінах порядку: якість, мови доріжок (короткі коди; порожньо — невідомі) і серії сезону."""

    resolution: str
    range: str
    source: str
    languages: tuple[str, ...] = ()
    episodes: int | None = None


def order(
    versions: Sequence[Version], languages: Sequence[str], *, tv_dv: bool = True
) -> list[int]:
    """Місця версій, що підходять, найкращі першими."""
    raise NotImplementedError
