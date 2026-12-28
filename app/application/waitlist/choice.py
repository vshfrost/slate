"""Вибір роздач листа з перевіреної видачі: умови запису, придатність для телевізора, порядок якості."""

from dataclasses import dataclass, replace

from application.ports.searches import SearchRecord, SearchRow
from application.search.language_picks import canonical, heading
from application.search.replies import screen_text, usable
from domain.settings.values import short_language
from domain.waitlist.choice import Release, fits, preference
from domain.waitlist.conditions import Conditions

_RESOLUTIONS = {"2160p": "4K", "1080p": "1080p", "720p": "720p"}
_SOURCES = {"cam": "cam", "remux": "remux", "bdrip": "bluray"}
_DEFAULT_SOURCE = (
    "web-dl"  # WEBRip, HDTV і невпізнане джерело — серед тих, що лишились у переліку
)
_HDR = {"Dolby Vision": "Dolby Vision", "HDR10": "HDR", "HDR10+": "HDR"}
OTHERS_SHOWN = 4


@dataclass(frozen=True, slots=True)
class Pick:
    """Підхожа роздача: місце в `record.rows`, чи годиться для стріму (інакше лише для скачування) і мова за пріоритетом умов."""

    index: int
    stream: bool
    language: str


def release_of(row: SearchRow) -> Release:
    """Рядок видачі в термінах умов запису; мови — з доріжок прочитаного файлу."""
    languages = dict.fromkeys(
        short for code in row.langs.split() if (short := short_language(code))
    )
    return Release(
        resolution=_RESOLUTIONS.get(row.res, ""),
        range=_HDR.get(row.hdr, "SDR"),
        source=_SOURCES.get(row.source, _DEFAULT_SOURCE),
        languages=tuple(languages),
    )


def ranked(record: SearchRecord, conditions: Conditions) -> list[Pick]:
    """Перевірені роздачі, що підходять умовам і телевізору (для стріму чи скачування), найкращі першими."""
    found: list[tuple[tuple[int, ...], Pick]] = []
    searched = {short_language(code) for code in record.languages}
    for index, row in enumerate(record.rows):
        stream, download = usable(record, row)
        release = release_of(row)
        if not (stream or download) or not fits(conditions, release):
            continue
        # Лише мови, що лишились у налаштуваннях: інших у видачі не групують і ▶️ для них нема.
        language = next(
            (
                code
                for code in conditions.languages
                if code in release.languages and code in searched
            ),
            None,
        )
        if language is None:
            continue
        found.append((preference(conditions, release), Pick(index, stream, language)))
    found.sort(key=lambda item: item[0], reverse=True)
    return [pick for _, pick in found]


def narrow(record: SearchRecord, conditions: Conditions) -> SearchRecord:
    """Перевірені роздачі, що не відповідають умовам запису, відсіяно: у видачі й виборі їх нема."""
    return replace(
        record,
        rows=tuple(
            row
            if not row.check or fits(conditions, release_of(row))
            else replace(row, unwanted=True)
            for row in record.rows
        ),
    )


def others(record: SearchRecord, picks: list[Pick], chosen: int) -> str:
    """Рядок про інші варіанти, крім вибраного: «Інші варіанти: Українською — 1080p»; порожньо — інших нема."""
    rest = [pick for pick in picks if pick.index != chosen]
    named = [
        f"{heading(canonical(pick.language) or pick.language, record.original)} — "
        + screen_text(record.rows[pick.index])
        + ("" if pick.stream else " · ⬇️ скачати")
        for pick in rest[:OTHERS_SHOWN]
    ]
    if not named:
        return ""
    more = "…" if len(rest) > OTHERS_SHOWN else ""
    return "Інші варіанти: " + "; ".join(named) + more
