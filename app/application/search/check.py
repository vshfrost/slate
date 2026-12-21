"""Перевірка файлу роздачі: тимчасовий торент у TorrServer → ffprobe найбільшого файлу → вердикт."""

from collections import Counter
from collections.abc import Callable, Mapping
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import dataclass, field, replace
from datetime import timedelta
from typing import cast
from uuid import UUID

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import MessageEdit, Messenger, SentMessage
from application.ports.probe import FileProbe, ProbeFailed
from application.ports.searches import (
    SEARCH_TTL,
    SearchRecord,
    SearchRow,
    SearchUnitOfWork,
)
from application.ports.torrents import TorrentStreamer, TorrentsUnavailable
from application.search import replies
from application.search.owned import OwnedLookup
from domain.releases import ownership
from domain.releases.chain_profile import ChainConfig, effective_hdr
from domain.releases.file_check import FileAnalysis, Verdict, analyze
from domain.releases.release_parse import DvProfile, parse_release
from domain.viewing.advisor import AdviceRequest, AdvisorConfig, advise

CHECK_JOB = "check"
SEARCH_CHECK_JOB = "search_check"
SEARCH_DELIVER_JOB = "search_deliver"
CHECK_TITLE = ownership.CHECK_TITLE
CHECK_LIMIT = timedelta(seconds=60)  # на одну роздачу: від списку до висновку
SPEED_SECONDS = 8.0  # стільки міряємо швидкість перед ffprobe
_UKRAINIAN = ("ukr", "uk")


@dataclass(frozen=True, slots=True, kw_only=True)
class FileCheck:
    analysis: FileAnalysis
    reason: str = ""  # для UNKNOWN: чому
    info_hash: str = ""
    owned: str | None = None  # позначка «вже є» до перевірки; None — не дізнались
    left_behind: bool = False  # тимчасовий торент не вдалося прибрати
    file_bytes: int | None = None  # перевірений файл: найбільший у роздачі
    measured_mbps: float | None = None  # None — не виміряно


class _Failed(Exception):
    """Перевірку не зроблено; текст іде людині."""


@dataclass(frozen=True, kw_only=True)
class CheckFile:
    streamer: TorrentStreamer
    probe: FileProbe
    owned: OwnedLookup
    clock: Clock
    chain: ChainConfig
    advisor: AdvisorConfig
    space_bytes: int
    # Замок на додавання й прибирання тимчасового торента; перевірки йдуть одночасно.
    cleanup: AbstractAsyncContextManager[object] = field(default_factory=nullcontext)
    # Скільки перевірок зараз тримають торент: останню з них прибирає.
    _holders: Counter[str] = field(default_factory=Counter, init=False)

    async def execute(self, row: SearchRow) -> FileCheck:
        """Торент, якого в TorrServer не було, прибирається — і після збою."""
        deadline = self.clock.now() + CHECK_LIMIT

        def left() -> float:
            seconds = (deadline - self.clock.now()).total_seconds()
            if seconds <= 0:
                raise _Failed("вичерпано 60 с")
            return seconds

        ours = ""  # hash, який прибираємо після перевірки
        added = False
        left_behind = False
        info_hash = row.info_hash
        owned: str | None = None
        file_bytes: int | None = None
        measured: float | None = None
        try:
            # Без списку не знаємо, чий торент: тоді нічого не додаємо.
            present = await self.streamer.listed()
            snapshot = await self.owned.snapshot(present)
            source = await self.streamer.load(row.link, left())
            info_hash = source.info_hash
            owned = snapshot.label(info_hash)
            async with self.cleanup:
                # Свіжий список: поки читали .torrent, інша задача могла додати чи прибрати.
                title = (await self.streamer.listed()).get(info_hash)
                if title is None or title == CHECK_TITLE:
                    # CHECK_TITLE — торент іншої перевірки чи лишок перерваної.
                    ours = info_hash  # ще до add: збій після прийняття теж прибираємо
                    self._holders[ours] += 1
                if title is None:
                    await self.streamer.add(source, CHECK_TITLE, left())
            added = bool(ours)
            # Чужий торент не міряємо: скачаний чи на паузі, він нічого не качає.
            analysis, file_bytes, measured = await self._analyze(
                info_hash, left, measure=added
            )
            reason = ""
        except (TorrentsUnavailable, ProbeFailed, _Failed) as error:
            analysis, reason = FileAnalysis(verdict=Verdict.UNKNOWN), str(error)
        finally:
            if ours:
                try:
                    await self._release(ours)
                except TorrentsUnavailable:
                    left_behind = added
        return FileCheck(
            analysis=analysis,
            reason=reason,
            info_hash=info_hash,
            owned=owned,
            left_behind=left_behind,
            file_bytes=file_bytes,
            measured_mbps=measured,
        )

    async def _release(self, info_hash: str) -> None:
        """Прибирає тимчасовий торент, коли він нікому не потрібен і досі тимчасовий."""
        async with self.cleanup:
            self._holders[info_hash] -= 1
            if self._holders[info_hash] > 0:
                return
            del self._holders[info_hash]
            # Стрім чи серіал могли тим часом узяти його під своєю назвою.
            if (await self.streamer.listed()).get(info_hash) == CHECK_TITLE:
                await self.streamer.remove(info_hash)

    async def _analyze(
        self, info_hash: str, left: Callable[[], float], *, measure: bool
    ) -> tuple[FileAnalysis, int, float | None]:
        """(висновок, розмір файлу, виміряна швидкість)."""
        files = await self.streamer.files(info_hash, left())
        if not files:
            raise _Failed("TorrServer не віддав список файлів за 60 с")
        biggest = max(files, key=lambda f: f.length)
        url = self.streamer.stream_url(info_hash, biggest.id)
        measured = await self._speed(info_hash, biggest.id, left) if measure else None
        data = await self.probe.probe(url, left())
        analysis = analyze(
            data.info,
            moov_at_end=data.moov_at_end,
            interleave_gap=data.interleave_gap,
        )
        return analysis, biggest.length, measured

    async def _speed(
        self, info_hash: str, file_id: int, left: Callable[[], float]
    ) -> float | None:
        """Пік швидкості, поки TorrServer наповнює буфер, Мбіт/с; `None` — не виміряно.

        Не довше половини часу, що лишився: решта — для ffprobe.
        """
        try:
            # Прогрів змушує TorrServer качати на повну; ffprobe потім читає вже з буфера.
            await self.streamer.preload(info_hash, file_id)
            peak = await self.streamer.peak_speed(
                info_hash, min(SPEED_SECONDS, left() / 2)
            )
        except TorrentsUnavailable:
            return None
        return peak or None

    def apply(self, row: SearchRow, check: FileCheck) -> SearchRow:
        """Рядок видачі з висновком: порада й мова — з файлу, профіль Dolby Vision виправляє HDR."""
        row = replace(
            row,
            check=replies.short_verdict(check.analysis.verdict),
            info_hash=check.info_hash,
            owned=row.owned if check.owned is None else check.owned,
        )
        if check.analysis.verdict is not Verdict.UNKNOWN:
            row = self._from_file(row, check)
        found = check.analysis.dv_profile
        named = parse_release(row.title, row.indexer)
        if found is None:
            return row
        if found == named.dv_profile:
            return replace(row, hdr=effective_hdr(named, self.chain).hdr, dv_note="")
        real = replace(named, dv_profile=cast(DvProfile, found))
        was = effective_hdr(named, self.chain).hdr
        now = effective_hdr(real, self.chain).hdr
        return replace(
            row, hdr=now, dv_note=replies.dv_note(named, found, was=was, now=now)
        )

    def _from_file(self, row: SearchRow, check: FileCheck) -> SearchRow:
        """Мова — з доріжок файлу; порада — з його тривалості, розміру й заміру.

        Без тривалості у файлі порада лишається з пошуку.
        """
        analysis = check.analysis
        row = replace(row, ua=any(t.language in _UKRAINIAN for t in analysis.audio))
        if not analysis.duration:
            return row
        advice = advise(
            AdviceRequest(
                title=row.title,
                size_bytes=row.size,
                seeders=row.seeders,
                leechers=row.leechers,
                runtime_min=analysis.duration / 60,
                episodes=1,
                space_bytes=self.space_bytes,
                file_bytes=check.file_bytes,
                measured_mbps=check.measured_mbps,
            ),
            self.advisor,
        )
        return replace(row, advice=advice.advice)


@dataclass(frozen=True, kw_only=True)
class _CheckJob:
    uow: Callable[[], SearchUnitOfWork]
    messenger: Messenger
    check_file: CheckFile
    clock: Clock

    async def _fresh(self, search_id: UUID) -> SearchRecord | None:
        async with self.uow() as tx:
            record = await tx.searches.get(search_id)
        if record is None or self.clock.now() - record.created_at >= SEARCH_TTL:
            return None
        return record

    async def _record(
        self, search_id: UUID, index: int, row: SearchRow, check: FileCheck
    ) -> tuple[SearchRecord | None, SearchRow]:
        """Записує висновок у пошук; (пошук з ним, оновлений рядок)."""
        async with self.uow() as tx:
            # Перечитуємо під замком: поруч пишуть інші перевірки, людина гортає.
            record = await tx.searches.get(search_id, for_update=True)
            if record is None:
                return None, self.check_file.apply(row, check)
            rows = list(record.rows)
            rows[index] = updated = self.check_file.apply(rows[index], check)
            record = replace(record, rows=tuple(rows))
            await tx.searches.save(record)
            await tx.commit()
        return record, updated


class RunCheck(_CheckJob):
    """Задача кнопки «🔎 Перевірити»: висновок замінює «перевіряю…»."""

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        sent = SentMessage(str(payload["message_id"]))
        search_id = UUID(str(payload["search_id"]))
        index = int(str(payload["number"])) - 1
        record = await self._fresh(search_id)
        if record is None:
            expired = replies.search_expired()
            await self.messenger.edit(
                sent, MessageEdit(title=expired.title, text=expired.text)
            )
            return
        row = record.rows[index]
        check = await self.check_file.execute(row)
        record, row = await self._record(search_id, index, row, check)
        if record is not None:
            text, buttons = replies.results(record, record.page)
            await self.messenger.edit(
                SentMessage(record.message_id), MessageEdit(text=text, buttons=buttons)
            )
        await self.messenger.edit(
            sent, MessageEdit(text=replies.check_report(row, check))
        )


@dataclass(frozen=True, kw_only=True)
class SearchCheck(_CheckJob):
    """Задача пошуку: перевірка однієї роздачі."""

    queue: JobQueue
    # Несподіваний збій перевірки: сюди йде тип помилки (для логу).
    crashed: Callable[[str], None] = lambda _: None

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Остання перевірка пошуку ставить надсилання результату.

        Повтор задачі готового висновку не переперевіряє.
        """
        search_id = UUID(str(payload["search_id"]))
        index = int(str(payload["index"]))
        record = await self._fresh(search_id)
        if record is None:
            return
        row = record.rows[index]
        if not row.check:
            check = await self._checked(row)
            record, _ = await self._record(search_id, index, row, check)
        if record is not None and all(r.check for r in record.rows):
            await self.queue.enqueue(
                SEARCH_DELIVER_JOB,
                {"search_id": search_id.hex},
                unique_key=f"{SEARCH_DELIVER_JOB}:{search_id.hex}",
            )

    async def _checked(self, row: SearchRow) -> FileCheck:
        """Будь-який збій — «не вдалося перевірити»: пошук іде далі."""
        try:
            return await self.check_file.execute(row)
        except Exception as error:
            # Без тексту помилки: у ньому може бути лінк.
            self.crashed(type(error).__name__)
            return FileCheck(
                analysis=FileAnalysis(verdict=Verdict.UNKNOWN),
                reason="несподіваний збій",
                info_hash=row.info_hash,
            )
