"""Калібрування швидкості рою за журналом замірів (чиста функція; сам журнал зберігає SL-9)."""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass, replace

from domain.viewing.advisor import AdvisorConfig

MIN_SAMPLES = 10  # стільки замірів трекера потрібно, щоб медіана замінила дефолти


@dataclass(frozen=True, slots=True)
class SpeedSample:
    """Замір фактичної швидкості; `seeders`/`leechers` — з пошуку, `None` — невідомо."""

    tracker: str
    seeders: int | None
    leechers: int | None
    mbps: float


def _median_ratio(
    samples: Sequence[SpeedSample], tracker: str, field: str
) -> float | None:
    """Медіана Мбіт/с на одного сідера (`seeders`) або лічера (`leechers`) для трекера; None — замірів < MIN_SAMPLES.

    Заміри без цього поля (0 або невідомо) і з від'ємною швидкістю пропускаються: ділити нема на що.
    """
    ratios = []
    for s in samples:
        count: int | None = getattr(s, field)
        if s.tracker == tracker and s.mbps >= 0 and count is not None and count > 0:
            ratios.append(s.mbps / count)
    return statistics.median(ratios) if len(ratios) >= MIN_SAMPLES else None


def calibrate(
    cfg: AdvisorConfig, samples: Sequence[SpeedSample], tracker: str
) -> AdvisorConfig:
    """Копія cfg, де per_seeder/per_leecher — медіана замірів трекера (не більше за link_mbps),
    коли замірів ≥ MIN_SAMPLES; інакше лишаються дефолти."""
    seeder = _median_ratio(samples, tracker, "seeders")
    leecher = _median_ratio(samples, tracker, "leechers")
    return replace(
        cfg,
        per_seeder=cfg.per_seeder
        if seeder is None
        else float(min(seeder, cfg.link_mbps)),
        per_leecher=cfg.per_leecher
        if leecher is None
        else float(min(leecher, cfg.link_mbps)),
    )
