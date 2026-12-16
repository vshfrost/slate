"""Назва торента в TorrServer зі збереженого рядка видачі (чиста функція без мережі й запису)."""

import re
from dataclasses import dataclass

from domain.releases.release_parse import Resolution, Source
from domain.releases.seasons import SEASON, season_of, title_episodes

_RES = {"2160p": "4K", "1080p": "1080p", "720p": "720p"}
_SOURCE = {
    "remux": "Remux",
    "web-dl": "WEB-DL",
    "webrip": "WEBRip",
    "bdrip": "BDRip",
    "hdtv": "HDTV",
}
SEASON_RANGE = re.compile(
    r"\bS(\d{1,2})\s*[-–—]\s*S?(\d{1,2})(?!\d)"
    r"|(?:сезон\w*|season)\s*(\d{1,2})\s*[-–—]\s*(\d{1,2})(?!\d)",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class StreamRow:
    """Рядок видачі зі збереженого кешу: повна назва роздачі, рік і розібрані поля."""

    title: str = ""
    year: str = ""
    res: Resolution = "other"
    source: Source = "other"
    ua_audio: bool = False


@dataclass(frozen=True, slots=True)
class WorkNames:
    """Назви твору українською й англійською; порожній рядок — назви нема."""

    ua: str = ""
    en: str = ""


def _seasons(title: str) -> str:
    """«S01», «S01–S02» для серіалу; порожньо для фільму."""
    m = SEASON_RANGE.search(title)
    if m:
        first, last = int(m[1] or m[3]), int(m[2] or m[4])
        if last > first:
            return f"S{first:02d}–S{last:02d}"
    if SEASON.search(title) or title_episodes(title) is not None:
        return f"S{season_of(title):02d}"
    return ""


def _names(row: StreamRow, names: WorkNames | None) -> str:
    ua, en = (names.ua.strip(), names.en.strip()) if names else ("", "")
    found = [n for n in (ua, en) if n]
    if found:
        if ua and en and ua.casefold() == en.casefold():
            return ua
        return " / ".join(found)
    return (
        re.split(r"/|\[", row.title, maxsplit=1)[0].strip(" .-_,")
        or row.title.strip()
        or "Без назви"
    )


def build_title(row: StreamRow, names: WorkNames | None, hdr: str) -> str:
    """«Назва UA / Name EN · S01 · 2021 · 4K Dolby Vision · Remux · UA»; відсутні частини пропускаються.

    `hdr` — що покаже екран (Dolby Vision/HDR10/SDR); SDR у назві не показується.
    """
    quality = " ".join(
        p for p in (_RES.get(row.res, ""), hdr if hdr != "SDR" else "") if p
    )
    parts = [
        _names(row, names),
        _seasons(row.title),
        row.year,
        quality,
        _SOURCE.get(row.source, ""),
        "UA" if row.ua_audio else "",
    ]
    return " · ".join(p for p in parts if p)
