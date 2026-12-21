"""Вибір для кожної мови: що стрімити (▶️) і що варто скачати (⬇️). Чисті функції без мережі й запису."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Candidate:
    """Роздача для вибору: мови доріжок і чи годиться для стріму й для скачування."""

    languages: tuple[str, ...]
    streamable: bool
    downloadable: bool


@dataclass(frozen=True, slots=True)
class Group:
    """Вибір для однієї мови: індекси роздач у вхідному списку; `None` — нема."""

    language: str
    stream: int | None
    download: int | None


def canonical(code: str) -> str | None:
    """Канонічний код мови з тега доріжки; `None` — мова не вказана."""
    raise NotImplementedError


def heading(language: str) -> str:
    """Назва групи: «Українською»."""
    raise NotImplementedError


def language_groups(candidates: Sequence[Candidate]) -> list[Group]:
    """Групи за мовами; `candidates` — найякісніші першими."""
    raise NotImplementedError
