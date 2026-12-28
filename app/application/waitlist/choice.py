"""Вибір роздач листа з перевіреної видачі: умови запису, придатність для телевізора, порядок якості."""

from dataclasses import dataclass

from application.ports.searches import SearchRecord, SearchRow
from domain.waitlist.choice import Release
from domain.waitlist.conditions import Conditions


@dataclass(frozen=True, slots=True)
class Pick:
    """Підхожа роздача: місце в `record.rows`, чи годиться для стріму (інакше лише для скачування) і мова за пріоритетом умов."""

    index: int
    stream: bool
    language: str


def release_of(row: SearchRow) -> Release:
    """Рядок видачі в термінах умов запису."""
    raise NotImplementedError


def ranked(record: SearchRecord, conditions: Conditions) -> list[Pick]:
    """Перевірені роздачі, що підходять умовам і телевізору (для стріму чи скачування), найкращі першими."""
    raise NotImplementedError
