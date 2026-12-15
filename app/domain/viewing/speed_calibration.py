"""Калібрування швидкості рою за журналом замірів (чиста функція; сам журнал зберігає SL-9)."""

from collections.abc import Sequence
from dataclasses import dataclass

from domain.viewing.advisor import AdvisorConfig

MIN_SAMPLES = 10  # стільки замірів трекера потрібно, щоб медіана замінила дефолти


@dataclass(frozen=True, slots=True)
class SpeedSample:
    """Замір фактичної швидкості; `seeders`/`leechers` — з пошуку, `None` — невідомо."""

    tracker: str
    seeders: int | None
    leechers: int | None
    mbps: float


def calibrate(
    cfg: AdvisorConfig, samples: Sequence[SpeedSample], tracker: str
) -> AdvisorConfig:
    return cfg
