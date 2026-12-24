"""Які роздачі пошуку перевіряти і в якому порядку (чиста функція без мережі й запису)."""

from collections.abc import Sequence
from typing import Protocol


class Checkable(Protocol):
    """Рядок пошуку, як його бачить відбір перевірки."""

    @property
    def res(self) -> str: ...

    @property
    def source(self) -> str: ...

    @property
    def hdr(self) -> str: ...

    @property
    def ua(self) -> bool: ...

    @property
    def seeders(self) -> int: ...


def check_order(rows: Sequence[Checkable]) -> list[int]:
    """Номери рядків для перевірки: від найкращого до найгіршого; майже мертві пропущено."""
    raise NotImplementedError
