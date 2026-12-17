"""Рішення авторемуксу: який файл брати, що з ним робити й чи годиться результат."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from domain.releases.file_check import FileAnalysis

RESERVE_BYTES = 5 * 1024**3
_EXTRA_SHARE = 10  # відео, менше за 1/10 головного, — семпл
_DURATION_TOLERANCE = 1.0  # секунд


class RemuxState(StrEnum):
    WAITING = "waiting"
    ANALYZING = "analyzing"
    REMUXING = "remuxing"
    DEFERRED = "deferred"
    DONE = "done"
    CLEAN = "clean"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class MainVideo:
    path: str | None  # None — відеофайлу нема
    several: bool = False  # кілька повноцінних відео (серіал): не чіпаємо


@dataclass(frozen=True, slots=True)
class Plan:
    remux: bool  # погане переплетення чи moov у кінці
    dv: bool  # Dolby Vision P7 → P8.1


def main_video(files: Sequence[tuple[str, int]]) -> MainVideo:
    """Найбільший файл; менші за 10% від нього (семпли, трейлери) не рахуються."""
    if not files:
        return MainVideo(None)
    path, biggest = max(files, key=lambda f: f[1])
    if sum(size * _EXTRA_SHARE >= biggest for _, size in files) > 1:
        return MainVideo(None, several=True)
    return MainVideo(path)


def plan(analysis: FileAnalysis, *, dv_enabled: bool, path: str) -> Plan:
    """DV переводимо лише в mkv з однією HEVC-доріжкою відео."""
    dv = (
        dv_enabled
        and analysis.dv_profile == "P7"
        and [track.codec for track in analysis.video] == ["hevc"]
        and path.lower().endswith(".mkv")
    )
    return Plan(remux=analysis.slow, dv=dv)


def required_bytes(size: int, *, dv: bool) -> int:
    """Тимчасовий файл (для DV ще й копія відеопотоку) плюс запас."""
    return size * (2 if dv else 1) + RESERVE_BYTES


def result_problem(before: FileAnalysis, after: FileAnalysis, *, dv: bool) -> str:
    """Чому результатом не можна замінити оригінал; порожньо — можна."""
    if _tracks(after) != _tracks(before):
        return "доріжки після ремуксу не збігаються"
    if (
        before.duration is None
        or after.duration is None
        or abs(after.duration - before.duration) > _DURATION_TOLERANCE
    ):
        return "тривалість після ремуксу не збігається"
    if dv and after.dv_profile != "P8":
        return "результат без Dolby Vision профілю 8"
    if not dv and after.dv_profile != before.dv_profile:
        return "після ремуксу пропав Dolby Vision"
    return "ремукс не прибрав проблему" if after.slow else ""


def _tracks(analysis: FileAnalysis) -> list[list[tuple[str, str]]]:
    groups = (analysis.video, analysis.audio, analysis.subtitles)
    return [[(track.codec, track.language) for track in group] for group in groups]
