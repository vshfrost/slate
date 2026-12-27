"""Скачування, що зупинилося: помилка qBittorrent, зниклі файли, відсутність даних."""

from enum import StrEnum

STALL_AFTER_SECONDS = 30 * 60  # без даних довше за це незавершене скачування «зависло»


class TorrentState(StrEnum):
    """Що торент робить, очима slate: решту станів qBittorrent адаптер зводить до цих."""

    ACTIVE = "active"  # качається, роздається чи чекає дані
    PAUSED = "paused"
    QUEUED = "queued"
    CHECKING = "checking"  # перевірка файлів
    ERROR = "error"  # qBittorrent сам повідомив про помилку
    MISSING_FILES = "missing_files"
    OTHER = "other"  # перенесення, виділення місця


class Problem(StrEnum):
    ERROR = "error"
    MISSING = "missing"
    STALLED = "stalled"

    @property
    def reason(self) -> str:
        return _REASONS[self]


_REASONS = {
    Problem.ERROR: "qBittorrent повідомив про помилку торента",
    Problem.MISSING: "файли зникли з диска",
    Problem.STALLED: "нема даних понад 30 хв",
}


def problem_of(
    state: TorrentState, *, progress: float, speed: int, idle_seconds: int | None
) -> Problem | None:
    """Чи зупинилось скачування. `idle_seconds` — скільки нема обміну даними, `None` — невідомо."""
    if state is TorrentState.ERROR:
        return Problem.ERROR
    if state is TorrentState.MISSING_FILES:
        return Problem.MISSING
    # Пауза, черга й перевірка файлів дані не качають, але помилкою не є.
    if (
        state is TorrentState.ACTIVE
        and progress < 1
        and speed <= 0
        and idle_seconds is not None
        and idle_seconds > STALL_AFTER_SECONDS
    ):
        return Problem.STALLED
    return None
