"""Назви, рік і ознака серіалу з назви запису старої історії (чиста функція)."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RecordTitle:
    """`names` — назви твору в порядку запису; `series` — у назві є сезон чи серії."""

    names: tuple[str, ...]
    year: int | None = None
    series: bool = False


def read_record_title(title: str) -> RecordTitle:
    raise NotImplementedError
