"""Вердикт за даними ffprobe (чисті функції)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class Verdict(StrEnum):
    STREAM_OK = "stream_ok"
    SLOW = "slow"
    BETTER_RELEASE = "better_release"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Track:
    index: int
    codec: str
    language: str
    title: str


@dataclass(frozen=True, slots=True, kw_only=True)
class FileAnalysis:
    verdict: Verdict
    problems: tuple[str, ...] = ()
    video: tuple[Track, ...] = ()
    audio: tuple[Track, ...] = ()
    subtitles: tuple[Track, ...] = ()
    dv_profile: str | None = None


def analyze(
    info: Mapping[str, Any],
    *,
    moov_at_end: bool = False,
    interleave_gap: int | None = None,
) -> FileAnalysis:
    return FileAnalysis(verdict=Verdict.UNKNOWN)


def sample_starts(info: Mapping[str, Any]) -> list[float]:
    return []


def interleave_gap(
    info: Mapping[str, Any],
    packets: Sequence[Mapping[str, Any]],
    starts: Sequence[float],
) -> int | None:
    return None
