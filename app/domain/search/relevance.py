"""Чи роздача — того твору, який шукали (чисті функції без мережі й запису)."""

from dataclasses import dataclass, field
from typing import Literal

type Fit = Literal["match", "doubt", "other"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Work:
    """Що каталог знає про знайдений твір: назви всіма мовами, рік і сезони серіалу."""

    kind: Literal["movie", "tv"]
    names: tuple[str, ...]
    year: int | None = None
    seasons: frozenset[int] = field(default_factory=frozenset)  # порожньо — невідомо


def judge(release: str, *, query: str, work: Work | None, current_year: int) -> Fit:
    """`other` — роздача іншого твору чи сезону; `doubt` — збіг сумнівний."""
    raise NotImplementedError
