"""Вибір роздач листа з перевіреної видачі: умови запису, придатність для телевізора, порядок якості."""

from dataclasses import dataclass, replace

from application.ports.searches import SearchRecord, SearchRow
from application.ports.viewing import Version
from application.search.language_picks import canonical, heading
from application.search.replies import screen_text, usable
from application.search.version_list import ordered
from domain.releases.release_parse import parse_release
from domain.releases.seasons import title_episodes
from domain.settings.values import short_language
from domain.waitlist.choice import Release, fits
from domain.waitlist.conditions import Conditions
from domain.waitlist.upgrade import OnScreen

_RESOLUTIONS = {"2160p": "4K", "1080p": "1080p", "720p": "720p"}
_SOURCES = {"cam": "cam", "remux": "remux", "bdrip": "bluray"}
_DEFAULT_SOURCE = (
    "web-dl"  # WEBRip, HDTV і невпізнане джерело — серед тих, що лишились у переліку
)
_HDR = {"Dolby Vision": "Dolby Vision", "HDR10": "HDR", "HDR10+": "HDR"}
OTHERS_SHOWN = 4
_HEIGHT_4K, _HEIGHT_1080P = 2000, 1000  # висота кадру файлу, від якої це 4K чи 1080p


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


def row_on_screen(row: SearchRow, *, series: bool) -> OnScreen:
    """Роздача видачі як версія для порівняння з тим, що на телевізорі."""
    found = title_episodes(row.title) if series else None
    return OnScreen(release_of(row), True, None if found is None else found[0])


def version_on_screen(version: Version) -> OnScreen:
    """Версія на телевізорі: якість з назви роздачі й даних файлу, мови з доріжок файлу.

    Файл не читали, а в назві української нема — мови невідомі: вони не вирішують.
    """
    parsed = parse_release(version.release_title or version.title)
    video = None if version.file is None else version.file.video
    resolution = _RESOLUTIONS.get(parsed.res, "")
    if not resolution and video is not None and video.height:
        resolution = (
            "4K"
            if video.height >= _HEIGHT_4K
            else "1080p"
            if video.height >= _HEIGHT_1080P
            else "720p"
        )
    range_ = (
        "Dolby Vision"
        if parsed.dv_profile is not None
        else "HDR"
        if parsed.hdr in ("HDR10", "HDR10+")
        else "SDR"
    )
    shown = "" if video is None else (video.hdr or "")
    if range_ == "SDR" and shown.startswith("Dolby Vision"):
        range_ = "Dolby Vision"
    elif range_ == "SDR" and shown in ("HDR10", "HDR10+", "HLG"):
        range_ = "HDR"
    audio = () if version.file is None else version.file.audio
    languages = tuple(
        dict.fromkeys(
            short
            for track in audio
            if track.language
            and (short := short_language(canonical(track.language) or track.language))
        )
    )
    if audio:
        known = True
    elif parsed.ua_audio:
        known, languages = True, ("uk",)
    else:
        known = False
    return OnScreen(
        Release(
            resolution=resolution,
            range=range_,
            source=_SOURCES.get(parsed.source, _DEFAULT_SOURCE),
            languages=languages,
        ),
        known,
        version.episodes,
    )


def ranked(record: SearchRecord, conditions: Conditions) -> list[Pick]:
    """Перевірені роздачі, що підходять умовам і телевізору (для стріму чи скачування), найкращі першими."""
    found: list[Pick] = []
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
        found.append(Pick(index, stream, language))
    # Порядок той самий, що й у версіях борди.
    places = ordered([record.rows[pick.index] for pick in found], conditions.languages)
    return [found[place] for place in places]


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
