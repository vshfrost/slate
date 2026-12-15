"""Назва торента в TorrServer (заглушка: реалізація в наступному коміті)."""

from dataclasses import dataclass

from domain.releases.release_parse import Resolution, Source


@dataclass(frozen=True, slots=True)
class StreamRow:
    title: str = ""
    year: str = ""
    res: Resolution = "other"
    source: Source = "other"
    ua_audio: bool = False


@dataclass(frozen=True, slots=True)
class WorkNames:
    ua: str = ""
    en: str = ""


def build_title(row: StreamRow, names: WorkNames | None, hdr: str) -> str:
    return ""
