"""Чим закінчилось скачування: тривалість і швидкість для журналу (`None` — невідомо)."""

from dataclasses import dataclass
from datetime import datetime

BITS = 8
MEGA = 1_000_000


@dataclass(frozen=True, slots=True)
class DownloadResult:
    complete: bool
    seconds: float | None = None
    average_mbps: float | None = None
    peak_mbps: float | None = None


def unfinished(peak_mbps: float | None) -> DownloadResult:
    """Скачування прибрали до завершення: тривалості й середньої нема."""
    return DownloadResult(complete=False, peak_mbps=peak_mbps)


def finished(
    started_at: datetime, finished_at: datetime, size: int, peak_mbps: float | None
) -> DownloadResult:
    """Тривалість — від додавання до кінця; середня — розмір за цей час, Мбіт/с."""
    seconds = (finished_at - started_at).total_seconds()
    average = size * BITS / seconds / MEGA if seconds > 0 and size > 0 else None
    return DownloadResult(
        complete=True, seconds=seconds, average_mbps=average, peak_mbps=peak_mbps
    )
