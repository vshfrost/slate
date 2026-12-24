"""Мови озвучення, прямо названі в назві роздачі: чи варто перевіряти файл. Чиста функція без мережі й запису."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class NamedLanguages:
    """`languages` — коди ISO 639-1 у порядку назви; `multi` — є позначка кількох мов (`MULTi`, `Dual`)."""

    languages: tuple[str, ...]
    multi: bool


def named_languages(title: str) -> NamedLanguages:
    raise NotImplementedError


def worth_checking(title: str, languages: Sequence[str]) -> bool:
    raise NotImplementedError
