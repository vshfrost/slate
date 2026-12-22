"""Задача заміру швидкості рою після додавання на стрім.

Замір триває 60 с відрізками по 2 с: кожен — окрема задача, тож він не займає місце воркера надовго.
Пік записується в запис журналу `views` завжди, коли його виміряли. У журнал замірів для порад він
потрапляє, лише коли не менший за 5 Мбіт/с: менший — не швидкість рою, а простій.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.searches import SearchRow
from application.ports.torrents import TorrentStreamer, TorrentsUnavailable
from application.ports.viewing import ViewingUnitOfWork
from domain.viewing.speed_calibration import SpeedSample

MEASURE_JOB = "measure"
MEASURE_FOR = timedelta(seconds=60)
STEP = timedelta(seconds=2)
MIN_PEAK_MBPS = 5.0


def measure_payload(
    sample_id: UUID, info_hash: str, row: SearchRow, added_at: datetime
) -> tuple[str, dict[str, JsonValue]]:
    """Вид і дані першої задачі заміру."""
    return MEASURE_JOB, {
        "sample_id": sample_id.hex,
        "info_hash": info_hash,
        "tracker": row.indexer,
        "seeders": None if row.seeders < 0 else row.seeders,
        "leechers": row.leechers,
        "until": (added_at + MEASURE_FOR).isoformat(),
        "peak": None,
        "step": 0,
    }


@dataclass(frozen=True, kw_only=True)
class MeasureSpeed:
    uow: Callable[[], ViewingUnitOfWork]
    queue: JobQueue
    clock: Clock
    streamer: TorrentStreamer

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        sample_id = UUID(str(payload["sample_id"]))
        info_hash = str(payload["info_hash"])
        until = datetime.fromisoformat(str(payload["until"]))
        seen = payload["peak"]
        peak = None if seen is None else float(str(seen))  # None — ще не виміряно
        left = until - self.clock.now()
        gone = False
        if left > timedelta(0):
            try:
                speed = await self.streamer.peak_speed(
                    info_hash, min(left, STEP).total_seconds()
                )
                gone = speed is None
                if speed is not None:
                    peak = speed if peak is None else max(peak, speed)
            except TorrentsUnavailable:
                pass  # наступний відрізок спробує знову
        if not gone and self.clock.now() < until:
            step = int(str(payload["step"])) + 1
            await self.queue.enqueue(
                MEASURE_JOB,
                {**payload, "peak": peak, "step": step},
                unique_key=f"measure:{sample_id.hex}:{step}",
            )
            return
        seeders, leechers = payload["seeders"], payload["leechers"]
        async with self.uow() as tx:
            await tx.viewing.set_peak_speed(sample_id, peak)
            if peak is not None and peak >= MIN_PEAK_MBPS:
                sample = SpeedSample(
                    tracker=str(payload["tracker"]),
                    seeders=None if seeders is None else int(str(seeders)),
                    leechers=None if leechers is None else int(str(leechers)),
                    mbps=peak,
                )
                await tx.viewing.add_sample(sample_id, sample, self.clock.now())
            await tx.commit()
