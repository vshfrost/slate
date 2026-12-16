"""Що лягає в бібліотеку Jellyfin: теки, файли `.strm` і їхній вміст (чисті функції)."""

from collections.abc import Sequence
from dataclasses import dataclass

from domain.releases.stream_title import WorkNames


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
    return name


def stream_line(base: str, info_hash: str, file_id: int) -> str:
    return ""


def library_name(names: WorkNames, release_title: str) -> str:
    return ""


def release_year(title: str) -> int | None:
    return None


def movie_entries(
    name: str, year: int | None, files: Sequence[TorrentFile]
) -> tuple[StrmEntry, ...]:
    return ()


def series_entries(
    name: str, year: int | None, files: Sequence[TorrentFile], release_title: str
) -> tuple[StrmEntry, ...]:
    return ()
