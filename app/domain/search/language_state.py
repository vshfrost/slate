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


def _open_tracks(tracks: Sequence[AudioFacts]) -> int:
    """Скільки доріжок без позначки й без мови в назві доріжки: їхню мову можна лише припустити."""
    return sum(
        1
        for t in tracks
        if _tagged(t) is None and not track_title_languages(t.title or "")
    )


def _release_candidates(tracks: Sequence[AudioFacts], release_title: str) -> list[str]:
    """Мови з назви роздачі, яких не підтверджує жодна підписана доріжка."""
    tags = [_tagged(track) for track in tracks]
    return [
        named for named in named_languages(release_title).languages if named not in tags
    ]


def track_languages(
    tracks: Sequence[AudioFacts], release_title: str
) -> tuple[TrackLanguage, ...]:
    """Позначка мови доріжки → назва доріжки → назва роздачі (лише для непідписаних доріжок).

    Мови з назви роздачі роздаються доріжкам по черзі, лише коли їх не більше, ніж доріжок без мови:
    інакше незрозуміло, яка доріжка яка, і вони лишаються `unknown`.
    """
    from_title = _release_candidates(tracks, release_title)
    if len(from_title) > _open_tracks(tracks):
        from_title = []
    result: list[TrackLanguage] = []
    for track in tracks:
        if (tag := _tagged(track)) is not None:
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
    потрібної мови нема, а якась доріжка лишилась без підпису й без мови в назві — `unknown`;
    усі доріжки названі — `None`. Назва роздачі сама версію не ховає: вона лише здогад про доріжки без підпису.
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
    if _open_tracks(tracks) or not found:
        named = _release_candidates(tracks, release_title)
        if _open_tracks(tracks) and any(code in wanted for code in named):
            return Judgement("likely", languages)
        return Judgement("unknown", languages)
    return Judgement(None, languages)
