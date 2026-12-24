"""Замір файлу `.torrent`: підключитися → міряти швидкість → прочитати відео → порада. Плюс прибирання."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import timedelta
from uuid import UUID

from application.ports.clock import Clock
from application.ports.job_queue import JsonValue
from application.ports.probe import FileProbe, ProbeFailed
from application.ports.torrent_files import (
    STORED_LINK,
    Stage,
    TorrentFileRecord,
    TorrentFileUnitOfWork,
)
from application.ports.torrents import (
    TorrentSource,
    TorrentStreamer,
    TorrentsUnavailable,
)
from application.search import replies
from application.settings.profile import CurrentProfile
from application.temporary_torrents import TemporaryTorrents
from application.torrent_file.start import StartTorrentFile
from domain.releases.file_check import analyze
from domain.releases.library import TorrentFile, feature_files
from domain.releases.ownership import CHECK_TITLE
from domain.viewing.advisor import AdviceRequest, advise

CHECK_LIMIT = timedelta(seconds=60)  # від підключення до висновку
SPEED_SECONDS = 8.0  # стільки міряємо швидкість
SLICE_SECONDS = 2.0  # відрізок заміру: між ними перевіряємо, чи людина вже вибрала
UNEXPECTED = "несподіваний збій"
NO_FILES = "TorrServer не віддав список файлів за 60 с"
NO_DURATION = "у файлі нема тривалості"
NOT_MEASURED = "швидкість не виміряно"
_RUNNING = (Stage.CONNECTING, Stage.MEASURING, Stage.READING)


class _Failed(Exception):
    """Замір не вдався; текст іде людині."""


@dataclass(frozen=True, kw_only=True)
class MeasureTorrentFile:
    """Задача: тимчасовий торент у TorrServer живе лише поки міряємо й читаємо."""

    uow: Callable[[], TorrentFileUnitOfWork]
    streamer: TorrentStreamer
    probe: FileProbe
    clock: Clock
    profile: CurrentProfile
    starter: StartTorrentFile
    temporary: TemporaryTorrents
    # Збій, якого не чекали: сюди йде лише тип помилки (у тексті може бути вміст файлу).
    warn: Callable[[str], None] = lambda _: None
    speed_seconds: float = SPEED_SECONDS

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Повтор після збою міряє заново; готовий чи вибраний файл не чіпає."""
        record_id = UUID(hex=str(payload["id"]))
        record = await self._get(record_id)
        if record is None or record.content is None or record.stage not in _RUNNING:
            return
        stopped = False
        try:
            stopped = await self._measure(record, record.content)
        except (TorrentsUnavailable, ProbeFailed, _Failed) as error:
            await self._finish(record_id, stage=Stage.FAILED, reason=str(error))
        except Exception as error:
            # Без тексту помилки: у ньому може бути вміст файлу.
            self.warn(f"Замір файлу .torrent впав: {type(error).__name__}")
            await self._finish(record_id, stage=Stage.FAILED, reason=UNEXPECTED)
        if stopped:
            return
        await self.starter.decide_if_asked(record_id)

    async def _measure(self, record: TorrentFileRecord, content: bytes) -> bool:
        """`True` — людина вибрала раніше, замір зупинено."""
        deadline = self.clock.now() + CHECK_LIMIT

        def left() -> float:
            seconds = (deadline - self.clock.now()).total_seconds()
            if seconds <= 0:
                raise _Failed("вичерпано 60 с")
            return seconds

        source = TorrentSource(
            info_hash=record.info_hash,
            link=f"{STORED_LINK}{record.id.hex}",
            content=content,
        )
        added = False
        try:
            added = await self.temporary.take(self.streamer, source, left)
            files = await self.streamer.files(record.info_hash, left())
            if not files:
                raise _Failed(NO_FILES)
            biggest = max(feature_files(files) or files, key=lambda f: f.length)
            await self._stage(record.id, Stage.MEASURING)
            # Чужий торент не міряємо: скачаний чи на паузі, він нічого не качає.
            measured = None
            if added:
                measured, stopped = await self._speed(record, biggest, left)
                if stopped:
                    return True
            await self._stage(record.id, Stage.READING)
            data = await self.probe.probe(
                self.streamer.stream_url(record.info_hash, biggest.id), left()
            )
            analysis = analyze(
                data.info,
                moov_at_end=data.moov_at_end,
                interleave_gap=data.interleave_gap,
            )
        finally:
            if added:
                await self._release(record.info_hash)
        advice = None
        if measured is not None and analysis.duration:
            profile = await self.profile.current()
            advice = advise(
                AdviceRequest(
                    title=record.name,
                    size_bytes=record.size,
                    seeders=-1,
                    leechers=0,
                    runtime_min=analysis.duration / 60,
                    episodes=1,
                    space_bytes=profile.limit_bytes,
                    file_bytes=biggest.length,
                    measured_mbps=measured,
                ),
                profile.advisor,
            )
        async with self.uow() as tx:
            fresh = await tx.torrent_files.get(record.id, for_update=True)
            if fresh is None:
                return True
            fresh = replace(
                fresh,
                measured_mbps=measured,
                bitrate_mbps=None if advice is None else advice.bitrate_mbps,
                advice="" if advice is None else advice.advice,
                limiter="" if advice is None else advice.limiter,
                check=replies.short_verdict(analysis.verdict),
                file=analysis.facts,
                reason=""
                if advice is not None
                else (NO_DURATION if measured is not None else NOT_MEASURED),
            )
            if fresh.choice is None:
                fresh = replace(
                    fresh, stage=Stage.READY if advice is not None else Stage.UNMEASURED
                )
            await tx.torrent_files.save(fresh)
            await tx.commit()
        return False

    async def _speed(
        self,
        record: TorrentFileRecord,
        biggest: TorrentFile,
        left: Callable[[], float],
    ) -> tuple[float | None, bool]:
        """(пік швидкості Мбіт/с чи `None` — не виміряно; чи людина вибрала раніше)."""
        try:
            # Прогрів змушує TorrServer качати на повну; ffprobe потім читає вже з буфера.
            await self.streamer.preload(record.info_hash, biggest.id)
            total = min(self.speed_seconds, left() / 2)
            peak, spent = 0.0, 0.0
            while spent < total:
                if await self._chosen(record.id):
                    return None, True
                step = min(SLICE_SECONDS, total - spent)
                value = await self.streamer.peak_speed(record.info_hash, step)
                if value is None:
                    break
                peak, spent = max(peak, value), spent + step
        except TorrentsUnavailable:
            return None, False
        return (peak or None), await self._chosen(record.id)

    async def _release(self, info_hash: str) -> None:
        try:
            await self.temporary.release(self.streamer, info_hash)
        except TorrentsUnavailable:
            self.warn("Тимчасовий торент не прибрано: його прибере розклад")

    async def _get(self, record_id: UUID) -> TorrentFileRecord | None:
        async with self.uow() as tx:
            return await tx.torrent_files.get(record_id)

    async def _chosen(self, record_id: UUID) -> bool:
        record = await self._get(record_id)
        return record is None or record.choice is not None

    async def _stage(self, record_id: UUID, stage: Stage) -> None:
        async with self.uow() as tx:
            record = await tx.torrent_files.get(record_id, for_update=True)
            if record is not None and record.choice is None:
                await tx.torrent_files.save(replace(record, stage=stage))
                await tx.commit()

    async def _finish(self, record_id: UUID, *, stage: Stage, reason: str) -> None:
        async with self.uow() as tx:
            record = await tx.torrent_files.get(record_id, for_update=True)
            if record is not None and record.choice is None:
                await tx.torrent_files.save(replace(record, stage=stage, reason=reason))
                await tx.commit()


@dataclass(frozen=True, kw_only=True)
class CleanTorrentFile:
    """Задача через 15 хв: файл без вибору зникає разом із тимчасовим торентом."""

    uow: Callable[[], TorrentFileUnitOfWork]
    streamer: TorrentStreamer
    temporary: TemporaryTorrents
    warn: Callable[[str], None] = lambda _: None

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        record_id = UUID(hex=str(payload["id"]))
        async with self.uow() as tx:
            record = await tx.torrent_files.get(record_id, for_update=True)
            if record is None:
                return
            if record.content is not None:
                stage = Stage.EXPIRED if record.choice is None else record.stage
                await tx.torrent_files.save(replace(record, content=None, stage=stage))
                await tx.commit()
        # Замір, перерваний збоєм, міг лишити тимчасовий торент.
        if self.temporary.holding(record.info_hash):
            return
        try:
            if (await self.streamer.listed()).get(record.info_hash) == CHECK_TITLE:
                await self.streamer.remove(record.info_hash)
        except TorrentsUnavailable:
            self.warn("Тимчасовий торент не прибрано")
