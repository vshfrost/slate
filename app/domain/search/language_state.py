"""Мови версії за її файлом: стан кожної доріжки й версії (чиста функція без мережі й запису)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from domain.releases.file_facts import AudioFacts

type State = Literal["confirmed", "likely", "unknown"]


@dataclass(frozen=True, slots=True)
class TrackLanguage:
    """Мова однієї доріжки (короткий код ISO 639-1; `None` — не встановлено) і наскільки ми певні."""

    language: str | None
    state: State


@dataclass(frozen=True, slots=True)
class Judgement:
    """`state` — `None`, коли всі доріжки названі й потрібної мови серед них нема: версію ховаємо.

    `languages` — встановлені мови: спершу зі списку налаштувань у його порядку, далі решта в порядку доріжок.
    """

    state: State | None
    languages: tuple[str, ...]


def track_languages(
    tracks: Sequence[AudioFacts], release_title: str
) -> tuple[TrackLanguage, ...]:
    """Позначка мови доріжки → назва доріжки → назва роздачі (лише для непідписаних доріжок)."""
    raise NotImplementedError


def judge(
    tracks: Sequence[AudioFacts], release_title: str, wanted: Sequence[str]
) -> Judgement:
    """Стан версії щодо мов із налаштувань `wanted`."""
    raise NotImplementedError
