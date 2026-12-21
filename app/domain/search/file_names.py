"""Чи файли роздачі — того твору, який вибрано (чисті функції без мережі й запису)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from domain.search.relevance import Work

type Outcome = Literal["match", "silent", "other_title", "other_season"]


@dataclass(frozen=True, slots=True)
class FilesVerdict:
    """`silent` — назви файлів нічого не кажуть; `found` — файли, що говорять про інше."""

    outcome: Outcome
    found: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Chosen:
    """Що людина вибрала: запит, назва роздачі й твір каталогу."""

    query: str
    release: str
    work: Work | None  # None — каталог твору не знає чи мовчить
    doubt: bool = False  # не певно, що роздача того твору: бачили її власну назву


def check_files(
    paths: Sequence[str], chosen: Chosen, *, current_year: int
) -> FilesVerdict:
    raise NotImplementedError
