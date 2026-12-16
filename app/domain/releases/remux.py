"""Рішення авторемуксу: який файл брати, що з ним робити й чи годиться результат."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from domain.releases.file_check import FileAnalysis

RESERVE_BYTES = 5 * 1024**3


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
    return MainVideo(None)


def plan(analysis: FileAnalysis, *, dv_enabled: bool, path: str) -> Plan:
    return Plan(remux=False, dv=False)


def required_bytes(size: int, *, dv: bool) -> int:
    return 0


def result_problem(before: FileAnalysis, after: FileAnalysis, *, dv: bool) -> str:
    """Чому результатом не можна замінити оригінал; порожньо — можна."""
    return ""
