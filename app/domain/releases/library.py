"""Що лягає в бібліотеку Jellyfin: теки, файли `.strm` і їхній вміст (чисті функції).

Формат перевірено на ТВ (SL-1): `movies/<Назва (Рік)>/<Назва (Рік)>.strm` і
`shows/<Назва (Рік)>/Season 01/<Назва> S01E01.strm`, усередині — один рядок з адресою потоку.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from domain.releases.seasons import SEASON, season_of
from domain.releases.stream_title import WorkNames

_NO_NAME = "Без назви"
_MAX_SEGMENT = 200  # байтів: межа імені файлу 255, ще « (2021)», « S01E01.strm» і тимчасовий суфікс
_VIDEO = re.compile(
    r"\.(mkv|mp4|m4v|avi|ts|m2ts|mov|wmv|mpg|mpeg|webm)$", re.IGNORECASE
)
_EXTRA = re.compile(
    r"(?<![a-zа-яіїєґ])(sample|trailer|трейлер|extras?|featurettes?|bonus)(?![a-zа-яіїєґ])",
    re.IGNORECASE,
)
_LINK = re.compile(r"[?&]link=([0-9a-f]+)&", re.IGNORECASE)
_SEASON_FOLDER = re.compile(r"Season (\d+)$")
_FORBIDDEN = re.compile(r'[/\\<>:"|?*\x00-\x1f\x7f]')
_YEAR = re.compile(r"(?<!\d)(19\d\d|20\d\d)(?!\d)")
# Усе, що йде в назві роздачі після самої назви твору.
_AFTER_NAME = re.compile(
    r"/|\[|\(|\b(?:2160p|1080p|720p|4k|uhd|web[-. ]?(?:dl|rip)|bdrip|brrip|bdremux|remux|hdtv)\b",
    re.IGNORECASE,
)
_SXXEXX = re.compile(r"(?<![a-z])s(\d{1,2})[ ._-]?e(\d{1,3})(?!\d)", re.IGNORECASE)
_NXNN = re.compile(r"(?<![\dx])(\d{1,2})x(\d{2})(?!\d)", re.IGNORECASE)
# Номер серії без сезону — у порядку довіри.
_EPISODE = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"(?<![a-zа-яіїєґ])(?:e|ep|episode|серія|серия|эпизод)[ ._#-]*(\d{1,3})(?!\d)",
        r"(?<!\d)(\d{1,3})[ ._-]*(?:серія|серия)",
        r"^(\d{1,3})(?=$|[ ._-])",
        r"(?<=[ _])-[ _](\d{1,3})(?=$|[ ._\[(])",
    )
]
_SEASON_DIR = re.compile(
    r"(?:^s|season|сезон)[ ._]*(\d{1,2})(?!\d)|(?<!\d)(\d{1,2})[ ._-]*сезон",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class TorrentFile:
    id: int
    length: int
    path: str = ""


@dataclass(frozen=True, slots=True)
class StrmEntry:
    """`path` — сегменти від кореня теки `.strm`; `file_id` — файл торента."""

    path: tuple[str, ...]
    file_id: int


def safe_segment(name: str) -> str:
    """Один сегмент шляху: без `/` і службових знаків, без пробілів і крапок по краях."""
    cleaned = " ".join(_FORBIDDEN.sub(" ", name).split()).strip(" .")
    cut = cleaned.encode()[:_MAX_SEGMENT].decode(errors="ignore").strip(" .")
    return cut or _NO_NAME


def stream_line(base: str, info_hash: str, file_id: int) -> str:
    return f"{base.rstrip('/')}/stream?link={info_hash}&index={file_id}&play"


def linked_hash(line: str) -> str | None:
    """Hash торента, на потік якого веде вміст `.strm` (нижній регістр); `None` — чужий файл."""
    found = _LINK.search(line)
    return found[1].lower() if found else None


def entries_season(entries: Sequence[StrmEntry]) -> int | None:
    """Сезон серіальних `.strm`; `None` — це фільм чи в роздачі кілька сезонів."""
    seasons = {
        int(found[1])
        for entry in entries
        if entry.path[0] == "shows" and (found := _SEASON_FOLDER.match(entry.path[-2]))
    }
    return seasons.pop() if len(seasons) == 1 else None


def links_to(line: str, info_hash: str) -> bool:
    """Чи веде вміст `.strm` на потік цього торента."""
    return f"link={info_hash}&".lower() in line.lower()


def release_year(title: str) -> int | None:
    """Рік з назви роздачі: у дужках, інакше останній («1917 2019» → 2019)."""
    bracketed = re.search(r"[(\[](19\d\d|20\d\d)\b", title)
    if bracketed:
        return int(bracketed[1])
    years = _YEAR.findall(title)
    return int(years[-1]) if years else None


def library_name(names: WorkNames, release_title: str) -> str:
    """Одна назва для теки: Jellyfin шукає опис за нею, тож «UA / EN» тут не годиться."""
    known = names.en.strip() or names.ua.strip()
    if known:
        return known
    name = _AFTER_NAME.split(release_title, maxsplit=1)[0]
    season = SEASON.search(name)
    if season:
        name = name[: season.start()]
    year = list(_YEAR.finditer(name))
    if year and year[-1].start() > 0:
        name = name[: year[-1].start()]
    return name.strip(" .-_,") or release_title.strip()


def _videos(files: Sequence[TorrentFile]) -> list[TorrentFile]:
    return [f for f in files if not f.path or _VIDEO.search(f.path)]


def _folder(name: str, year: int | None) -> str:
    return f"{safe_segment(name)} ({year})" if year else safe_segment(name)


def feature_files(files: Sequence[TorrentFile]) -> list[TorrentFile]:
    """Відеофайли самого твору: без семплів, трейлерів і бонусів."""
    found = []
    for file in _videos(files):
        *folders, file_name = file.path.split("/")
        # Перша тека — назва самого торента: у ній «Extras» може бути назвою серіалу.
        if not any(_EXTRA.search(part) for part in (*folders[1:], file_name)):
            found.append(file)
    return found


def episode_season(file_name: str) -> int | None:
    """Сезон із «S02E01» чи «2x01» у назві файлу."""
    named = _SXXEXX.search(file_name) or _NXNN.search(file_name)
    return int(named[1]) if named else None


def movie_entries(
    name: str, year: int | None, files: Sequence[TorrentFile]
) -> tuple[StrmEntry, ...]:
    """Один `.strm` на найбільший відеофайл; без відео — нічого."""
    videos = _videos(files)
    if not videos:
        return ()
    biggest = max(videos, key=lambda f: f.length)
    folder = _folder(name, year)
    return (StrmEntry(("movies", folder, f"{folder}.strm"), biggest.id),)


def episode_of(path: str, release_title: str) -> tuple[int, int] | None:
    """(сезон, серія) файлу; `None` — номера не розпізнати."""
    *folders, file_name = path.split("/")
    stem = _VIDEO.sub("", file_name)
    named = _SXXEXX.search(stem) or _NXNN.search(stem)
    if named:
        return int(named[1]), int(named[2])
    number = next((m for rx in _EPISODE if (m := rx.search(stem))), None)
    if number is None:
        return None
    for folder in reversed(folders):
        season = _SEASON_DIR.search(folder)
        if season:
            return int(season[1] or season[2]), int(number[1])
    return season_of(release_title), int(number[1])


def strm_episode(path: tuple[str, ...]) -> tuple[int, int] | None:
    """(сезон, серія) серіального `.strm` бібліотеки; `None` — не серіал чи номера не розпізнати."""
    if path[:1] != ("shows",) or len(path) == 1:
        return None
    season, named = _SEASON_FOLDER.match(path[-2]), _SXXEXX.search(path[-1])
    if season is None or named is None:
        return None
    return int(season[1]), int(named[2])


def series_entries(
    name: str, year: int | None, files: Sequence[TorrentFile], release_title: str
) -> tuple[StrmEntry, ...]:
    """По `.strm` на серію. Семпли, трейлери, бонуси й файли без номера пропускаються."""
    found: dict[tuple[int, int], TorrentFile] = {}
    # Найбільший перший: з двох файлів однієї серії лишається він.
    for file in sorted(feature_files(files), key=lambda f: -f.length):
        episode = episode_of(file.path, release_title)
        if episode is not None:
            found.setdefault(episode, file)
    title = safe_segment(name)
    folder = _folder(name, year)
    return tuple(
        StrmEntry(
            (
                "shows",
                folder,
                f"Season {season:02d}",
                f"{title} S{season:02d}E{number:02d}.strm",
            ),
            file.id,
        )
        for (season, number), file in sorted(found.items())
    )
