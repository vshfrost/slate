"""Мови версії за її файлом: стан кожної доріжки й версії (чиста функція без мережі й запису)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from domain.releases.file_facts import AudioFacts
from domain.search.title_languages import named_languages, track_title_languages
from domain.settings.values import short_language

type State = Literal["confirmed", "likely", "unknown"]

_NO_LANGUAGE = ("", "und", "zxx", "mul", "mis")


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


def _tagged(track: AudioFacts) -> str | None:
    """Мова з позначки доріжки; `None` — доріжка не підписана."""
    tag = (track.language or "").strip().lower()
    if tag in _NO_LANGUAGE:
        return None
    return short_language(tag) or tag


def track_languages(
    tracks: Sequence[AudioFacts], release_title: str
) -> tuple[TrackLanguage, ...]:
    """Позначка мови доріжки → назва доріжки → назва роздачі (лише для непідписаних доріжок).

    З назви роздачі беруться мови, яких не підтверджує жодна підписана доріжка.
    """
    tags = [_tagged(track) for track in tracks]
    from_title = [
        named for named in named_languages(release_title).languages if named not in tags
    ]
    result: list[TrackLanguage] = []
    for track, tag in zip(tracks, tags, strict=True):
        if tag is not None:
            result.append(TrackLanguage(tag, "confirmed"))
        elif named := track_title_languages(track.title or ""):
            result.append(TrackLanguage(named[0], "likely"))
        elif from_title:
            result.append(TrackLanguage(from_title.pop(0), "likely"))
        else:
            result.append(TrackLanguage(None, "unknown"))
    return tuple(result)


def judge(
    tracks: Sequence[AudioFacts], release_title: str, wanted: Sequence[str]
) -> Judgement:
    """Стан версії щодо мов із налаштувань `wanted`.

    Мова зі списку є на підписаній доріжці — `confirmed`; лише за назвою доріжки чи роздачі — `likely`;
    потрібної мови нема, а якась доріжка лишилась без мови — `unknown`; усі доріжки підписані — `None`.
    """
    found = track_languages(tracks, release_title)
    codes = dict.fromkeys(t.language for t in found if t.language is not None)
    languages = tuple(
        [code for code in wanted if code in codes]
        + [code for code in codes if code not in wanted]
    )
    states = {t.state for t in found if t.language in wanted}
    if "confirmed" in states:
        return Judgement("confirmed", languages)
    if "likely" in states:
        return Judgement("likely", languages)
    if any(t.state == "unknown" for t in found) or not found:
        return Judgement("unknown", languages)
    return Judgement(None, languages)
