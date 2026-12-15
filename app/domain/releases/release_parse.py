"""Розбір назви роздачі (заглушка: реалізація в наступному коміті)."""

from dataclasses import dataclass
from typing import Literal

type Resolution = Literal["2160p", "1080p", "720p", "other"]
type Source = Literal["cam", "remux", "web-dl", "webrip", "bdrip", "hdtv", "other"]
type Hdr = Literal["HDR10+", "HDR10", "SDR"]
type DvProfile = Literal["P5", "P7", "P8"]


@dataclass(frozen=True, slots=True)
class ParsedRelease:
    """`hdr is None` — лише Dolby Vision, без HDR10-шару."""

    res: Resolution
    source: Source
    hdr: Hdr | None
    dv_profile: DvProfile | None
    dv_profile_inferred: bool
    audio: str
    ua_audio: bool


def parse_release(title: str, tracker: str = "") -> ParsedRelease:
    return ParsedRelease("other", "other", "SDR", None, False, "", False)
