"""Перевірка файлу роздачі: тимчасовий торент у TorrServer → ffprobe найбільшого файлу → вердикт."""

from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.media import CatalogUnavailable, TitleCatalog
from application.ports.messenger import Messenger
from application.ports.probe import FileProbe, ProbeFailed
from application.ports.read_files import ReadFile, ReadFilesUnitOfWork
from application.ports.searches import (
    SEARCH_TTL,
    SearchRecord,
    SearchRow,
    SearchUnitOfWork,
)
from application.ports.torrents import TorrentFile, TorrentStreamer, TorrentsUnavailable
from application.search import replies
from application.search.language_picks import canonical
from application.search.owned import OwnedLookup
from application.search.second_try import second_try, summary
from application.settings.profile import CurrentProfile, ViewProfile
from application.temporary_torrents import TemporaryTorrents
from domain.releases import ownership
from domain.releases.chain_profile import effective_hdr
from domain.releases.file_check import (
    FileAnalysis,
    Verdict,
    analysis_of_facts,
    analyze,
)
from domain.releases.release_parse import DvProfile, parse_release
from domain.search.language_state import judge
from domain.series.episode_count import EpisodeCount, season_files
from domain.viewing.advisor import AdviceRequest, advise

SEARCH_CHECK_JOB = "search_check"
SEARCH_DELIVER_JOB = "search_deliver"
WAIT_DELIVER_JOB = "wait_deliver"  # те саме для перевірки листа очікування
CHECK_TITLE = ownership.CHECK_TITLE
CHECK_LIMIT = timedelta(seconds=60)  # на одну роздачу: від списку до висновку
RETRY_LIMIT = timedelta(seconds=120)  # те саме для другої спроби
LONG_LIMIT = timedelta(minutes=5)  # «Перевірити довше»: одна роздача
MEASURE_FRESH = timedelta(hours=1)  # стільки замір швидкості свіжий
# `run_at` перевірок: давній час плюс місце роздачі. Черга бере їх від найякіснішої, а
# перевірки одночасних пошуків чергуються, тож новий пошук не чекає всі перевірки старого.
CHECK_ORDER = datetime(2000, 1, 1, tzinfo=UTC)
# Перевірки листа очікування йдуть після перевірок людини: її пошук не чекає на лист.
WAIT_CHECK_ORDER = datetime(2000, 1, 2, tzinfo=UTC)
# Довша перевірка тримає одне з місць воркера до пʼяти хвилин, тож іде після звичайних.
LONG_CHECK_ORDER = datetime(2000, 1, 3, tzinfo=UTC)
EARLY_REFUSAL = 20.0  # с: нема ні пірів, ні списку файлів — далі не чекаємо
SPEED_SECONDS = 8.0  # стільки міряємо швидкість перед ffprobe


def check_order_of(record: SearchRecord) -> datetime:
    """З якого `run_at` ставляться перевірки пошуку: людини першими, листа очікування — після них."""
    return CHECK_ORDER if record.wait_id is None else WAIT_CHECK_ORDER


def deliver_job_of(record: SearchRecord) -> str:
    """Що робить, коли перевірено все: пошук людини надсилає результат, пошук листа — повідомлення листа."""
    return SEARCH_DELIVER_JOB if record.wait_id is None else WAIT_DELIVER_JOB


@dataclass(frozen=True, slots=True, kw_only=True)
class FileCheck:
    analysis: FileAnalysis
    reason: str = ""  # для UNKNOWN: чому
    info_hash: str = ""
    owned: str | None = None  # позначка «вже є» до перевірки; None — не дізнались
    left_behind: bool = False  # тимчасовий торент не вдалося прибрати
    file_bytes: int | None = None  # перевірений файл: найбільший у роздачі
    measured_mbps: float | None = None  # None — не виміряно
    files: tuple[TorrentFile, ...] = ()  # список файлів роздачі; порожньо — не отримано
    episodes: EpisodeCount | None = None  # серії сезону; None — файли не дали відповіді
    runtime_min: int | None = None  # тривалість за каталогом, коли файл її не дав


class _Failed(Exception):
    """Перевірку не зроблено; текст іде людині."""


@dataclass(frozen=True, kw_only=True)
class CheckFile:
    streamer: TorrentStreamer
    probe: FileProbe
    owned: OwnedLookup
    clock: Clock
    profile: CurrentProfile
    temporary: TemporaryTorrents = field(default_factory=TemporaryTorrents)
    speed_seconds: float = SPEED_SECONDS
    catalog: TitleCatalog | None = (
        None  # скільки серій має сезон; без нього total — з назви
    )
    # Памʼять прочитаних доріжок; None — файл читається щоразу.
    read_files: Callable[[], ReadFilesUnitOfWork] | None = None

    async def execute(
        self, row: SearchRow, limit: timedelta = CHECK_LIMIT
    ) -> FileCheck:
        """Торент, якого в TorrServer не було, прибирається — і після збою."""
        left = self._left_within(limit)
        seconds_total = int(limit.total_seconds())
        added = False  # тимчасовий торент, який прибираємо після перевірки
        left_behind = False
        info_hash = row.info_hash
        owned: str | None = None
        file_bytes: int | None = None
        measured: float | None = None
        listed: list[TorrentFile] = []
        try:
            read = await self._remembered(row.info_hash)
            # Без списку не знаємо, чий торент: тоді нічого не додаємо.
            present = await self.streamer.listed()
            snapshot = await self.owned.snapshot(present)
            source = await self.streamer.load(row.link, left())
            info_hash = source.info_hash
            owned = snapshot.label(info_hash)
            added = await self.temporary.take(self.streamer, source, left)
            # Чужий торент не міряємо: скачаний чи на паузі, він нічого не качає.
            biggest, measured = await self._analyze(
                info_hash, left, listed, measure=added, limit=seconds_total
            )
            file_bytes = biggest.length
            analysis = await self._read(info_hash, biggest, left, read)
            if read is None:
                await self._remember(row.info_hash, analysis)
            reason = ""
        except (TorrentsUnavailable, ProbeFailed, _Failed) as error:
            analysis, reason = FileAnalysis(verdict=Verdict.UNKNOWN), str(error)
        finally:
            if added:
                try:
                    await self.temporary.release(self.streamer, info_hash)
                except TorrentsUnavailable:
                    left_behind = True
        return FileCheck(
            analysis=analysis,
            reason=reason,
            info_hash=info_hash,
            owned=owned,
            left_behind=left_behind,
            file_bytes=file_bytes,
            measured_mbps=measured,
            files=tuple(listed),
        )

    def _left_within(self, limit: timedelta) -> Callable[[], float]:
        """Скільки секунд лишилось від цієї миті на `limit`; вичерпано — `_Failed`."""
        deadline = self.clock.now() + limit
        seconds_total = int(limit.total_seconds())

        def left() -> float:
            seconds = (deadline - self.clock.now()).total_seconds()
            if seconds <= 0:
                raise _Failed(f"вичерпано {seconds_total} с")
            return seconds

        return left

    async def remeasure(self, row: SearchRow) -> SearchRow | None:
        """Рядок із новим заміром швидкості; `None` — виміряти не вдалося. Тимчасовий торент прибирається."""
        left = self._left_within(CHECK_LIMIT)
        added = False
        info_hash = row.info_hash
        try:
            source = await self.streamer.load(row.link, left())
            info_hash = source.info_hash
            added = await self.temporary.take(self.streamer, source, left)
            # Чужий торент не міряємо: скачаний чи на паузі, він нічого не качає.
            _, measured = await self._analyze(
                info_hash,
                left,
                [],
                measure=added,
                limit=int(CHECK_LIMIT.total_seconds()),
            )
        except TorrentsUnavailable, _Failed:
            return None
        finally:
            if added:
                with suppress(TorrentsUnavailable):
                    await self.temporary.release(self.streamer, info_hash)
        if measured is None:
            return None
        return await self._measured(row, measured)

    async def _measured(self, row: SearchRow, mbps: float) -> SearchRow:
        """Порада за новим заміром: потрібна швидкість та сама, що була в рядку."""
        profile = await self.profile.current()
        advice = advise(
            AdviceRequest(
                title=row.title,
                size_bytes=row.size,
                seeders=row.seeders,
                leechers=row.leechers,
                runtime_min=None,
                episodes=1,
                space_bytes=profile.limit_bytes,
                measured_mbps=mbps,
                bitrate_mbps=row.bitrate_mbps,
            ),
            profile.advisor,
        )
        row = replace(
            row,
            speed_mbps=advice.speed_mbps,
            speed_source="measured",
            measured_at=self.clock.now().isoformat(),
        )
        if row.bitrate_mbps is None:
            return row
        return replace(row, advice=advice.advice)

    async def counted(
        self, record: SearchRecord, row: SearchRow, check: FileCheck
    ) -> FileCheck:
        """Серії сезону за файлами роздачі: вибраний сезон збірки, кількість — з назви чи каталогу.

        Фільм чи файли без номерів серій — `None`: видача тоді візьме кількість з назви.
        Тривалість, якої файл не дав, береться з каталогу.
        """
        check = await self._with_runtime(record, check)
        match = record.match
        if not check.files or (record.chosen and match and match.kind == "movie"):
            return check
        found = season_files(row.title, check.files, _season(record))
        if found is None:
            return check
        total = found.named_total
        if total is None and not row.doubt:
            total = await self._catalog_total(record, found.season)
        return replace(check, episodes=EpisodeCount(found.have, total, "files"))

    async def _with_runtime(self, record: SearchRecord, check: FileCheck) -> FileCheck:
        """Тривалість за каталогом — лише коли її нема у файлі, а швидкість виміряно."""
        match = record.match
        if (
            check.analysis.duration
            or check.measured_mbps is None
            or self.catalog is None
            or match is None
        ):
            return check
        try:
            return replace(check, runtime_min=await self.catalog.runtime_min(match))
        except CatalogUnavailable:
            return check

    async def _catalog_total(self, record: SearchRecord, season: int) -> int | None:
        """Скільки серій має сезон за каталогом; `None` — невідомо."""
        match = record.match
        if self.catalog is None or match is None or match.kind != "tv":
            return None
        try:
            return await self.catalog.season_episodes(match.tmdb_id, season)
        except CatalogUnavailable:
            return None

    async def _analyze(
        self,
        info_hash: str,
        left: Callable[[], float],
        listed: list[TorrentFile],
        *,
        measure: bool,
        limit: int,
    ) -> tuple[TorrentFile, float | None]:
        """(найбільший файл роздачі, виміряна швидкість)."""
        files = await self.streamer.files(info_hash, min(EARLY_REFUSAL, left()))
        if not files and not await self._has_peers(info_hash):
            raise _Failed("за 20 с нема ні пірів, ні списку файлів")
        files = files or await self.streamer.files(info_hash, left())
        if not files:
            raise _Failed(f"TorrServer не віддав список файлів за {limit} с")
        listed.extend(files)
        biggest = max(files, key=lambda f: f.length)
        measured = await self._speed(info_hash, biggest.id, left) if measure else None
        return biggest, measured

    async def _read(
        self,
        info_hash: str,
        file: TorrentFile,
        left: Callable[[], float],
        remembered: ReadFile | None,
    ) -> FileAnalysis:
        """Висновок за файлом; файл, що є в памʼяті, ffprobe не читає."""
        if remembered is not None:
            return analysis_of_facts(remembered.facts, remembered.slowness)
        data = await self.probe.probe(
            self.streamer.stream_url(info_hash, file.id), left()
        )
        return analyze(
            data.info,
            moov_at_end=data.moov_at_end,
            interleave_gap=data.interleave_gap,
        )

    async def _remembered(self, info_hash: str) -> ReadFile | None:
        """Що про файл роздачі прочитано раніше; без памʼяті чи без відомого hash — нічого."""
        if self.read_files is None or not info_hash:
            return None
        async with self.read_files() as tx:
            return await tx.read_files.get(info_hash)

    async def _remember(self, info_hash: str, analysis: FileAnalysis) -> None:
        """Вдало прочитане лишається в памʼяті; невдале туди не йде."""
        if self.read_files is None or not info_hash or analysis.facts is None:
            return
        async with self.read_files() as tx:
            await tx.read_files.remember(
                info_hash,
                ReadFile(analysis.facts, analysis.slowness),
                self.clock.now(),
            )
            await tx.commit()

    async def _has_peers(self, info_hash: str) -> bool:
        """Піри невідомі — вважаємо, що є: тоді роздачу чекаємо весь ліміт."""
        try:
            return await self.streamer.peers(info_hash) > 0
        except TorrentsUnavailable:
            return True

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
                info_hash, min(self.speed_seconds, left() / 2)
            )
        except TorrentsUnavailable:
            return None
        return peak or None

    async def apply(self, row: SearchRow, check: FileCheck) -> SearchRow:
        """Рядок видачі з висновком: порада й мова — з файлу, профіль Dolby Vision виправляє HDR."""
        profile = await self.profile.current()
        row = replace(
            row,
            check=replies.short_verdict(check.analysis.verdict),
            unread=check.analysis.verdict is Verdict.UNKNOWN,
            info_hash=check.info_hash,
            owned=row.owned if check.owned is None else check.owned,
        )
        if check.episodes is not None:
            row = replace(row, episodes=check.episodes)
        if check.analysis.verdict is not Verdict.UNKNOWN:
            row = replace(
                self._with_speed(row, check, profile, judged=True),
                file=check.analysis.facts,
            )
        else:
            row = self._with_speed(row, check, profile, judged=False)
        row = _by_language(row, check, profile.languages)
        found = check.analysis.dv_profile
        named = parse_release(row.title, row.indexer)
        if found is None:
            return row
        if found == named.dv_profile:
            return replace(row, hdr=effective_hdr(named, profile.chain).hdr, dv_note="")
        real = replace(named, dv_profile=cast(DvProfile, found))
        was = effective_hdr(named, profile.chain).hdr
        now = effective_hdr(real, profile.chain).hdr
        return replace(
            row, hdr=now, dv_note=replies.dv_note(named, found, was=was, now=now)
        )

    def _with_speed(
        self, row: SearchRow, check: FileCheck, profile: ViewProfile, *, judged: bool
    ) -> SearchRow:
        """Швидкість, потреба й порада: тривалість — з файлу, а без неї з каталогу.

        Виміряна швидкість лишається й тоді, коли файл не прочитано (`judged=False`): порада тоді не міняється.
        Без замір у цій перевірці лишається попередній замір рядка; без тривалості порада лишається з пошуку.
        """
        analysis = check.analysis
        minutes = analysis.duration / 60 if analysis.duration else check.runtime_min
        measured, measured_at = check.measured_mbps, self.clock.now().isoformat()
        if measured is None and row.speed_source == "measured":
            measured, measured_at = row.speed_mbps, row.measured_at
        if not minutes and measured is None:
            return row
        advice = advise(
            AdviceRequest(
                title=row.title,
                size_bytes=row.size,
                seeders=row.seeders,
                leechers=row.leechers,
                runtime_min=minutes or None,
                episodes=1,
                space_bytes=profile.limit_bytes,
                file_bytes=check.file_bytes,
                measured_mbps=measured,
            ),
            profile.advisor,
        )
        row = replace(
            row,
            speed_mbps=advice.speed_mbps,
            speed_source=_speed_source(advice.speed_mbps, measured),
            measured_at=measured_at if measured is not None else "",
        )
        if not minutes:
            return row
        row = replace(row, bitrate_mbps=advice.bitrate_mbps)
        return replace(row, advice=advice.advice) if judged else row


def _speed_source(speed: float | None, measured: float | None) -> str:
    if speed is None:
        return ""
    return "estimated" if measured is None else "measured"


def _season(record: SearchRecord) -> int | None:
    """Сезон, який вибрала людина."""
    return record.season if record.chosen else None


def _without_check(row: SearchRow) -> SearchRow:
    """Дострокове завершення: роздача лишається неперевіреною, як і майже мертві, і не потрапляє у видачу."""
    if row.check:
        return row
    return replace(row, check=replies.short_verdict(Verdict.UNKNOWN), unwanted=True)


def _by_language(
    row: SearchRow, check: FileCheck, languages: Sequence[str]
) -> SearchRow:
    """Мови версії — за її файлом: позначка доріжки, назва доріжки, назва роздачі для непідписаних доріжок.

    Файл не прочитано — мови невідомі, а версія лишається у видачі. Усі доріжки підписані, а потрібної мови
    нема — версія не потрібна й рахується як схована.
    """
    if check.analysis.verdict is Verdict.UNKNOWN:
        return replace(row, language_state="unknown", unwanted=False)
    audio = () if check.analysis.facts is None else check.analysis.facts.audio
    found = judge(audio, row.title, languages)
    established = " ".join(canonical(code) or code for code in found.languages)
    if found.state is None:
        return replace(
            row,
            langs=established,
            ua=False,
            unwanted=True,
            hidden="no_language",
            language_state="",
        )
    return replace(
        row,
        langs=established,
        ua="uk" in found.languages,
        unwanted=False,
        language_state=found.state,
    )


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
        self,
        search_id: UUID,
        index: int,
        row: SearchRow,
        check: FileCheck,
        *,
        retry: bool = False,
    ) -> tuple[SearchRecord | None, bool]:
        """Записує висновок у пошук; (пошук з ним, чи змінилась видача).

        Коли перевірено всі роздачі, нечитані 4K для мови без 4K для стріму ставляться на другу спробу.
        """
        async with self.uow() as tx:
            # Перечитуємо під замком: поруч пишуть інші перевірки, людина гортає.
            before = await tx.searches.get(search_id, for_update=True)
            if before is None:
                return None, False
            rows = list(before.rows)
            rows[index] = await self.check_file.apply(rows[index], check)
            if retry:
                rows[index] = replace(rows[index], retried=True)
            record = replace(before, rows=tuple(rows))
            skipped = replies.unneeded_rows(record)
            if skipped:
                record = replace(
                    record,
                    rows=tuple(
                        _without_check(r) if i in skipped else r
                        for i, r in enumerate(rows)
                    ),
                )
            record = _with_second_try(record)
            if not replies.is_checking(record):
                record = replace(record, finished_at=self.clock.now())
            await tx.searches.save(record)
            await tx.commit()
        return record, replies.results(before) != replies.results(record)


def _with_second_try(record: SearchRecord) -> SearchRecord:
    """Обрані для другої спроби роздачі знову неперевірені: видача каже, що перевірка триває."""
    chosen = dict(second_try(record))
    if not chosen:
        return record
    return replace(
        record,
        rows=tuple(
            replace(
                row,
                check="",
                unwanted=False,
                language_state="",
                retry_for=" ".join(chosen[i]),
            )
            if i in chosen
            else row
            for i, row in enumerate(record.rows)
        ),
    )


@dataclass(frozen=True, kw_only=True)
class SearchCheck(_CheckJob):
    """Задача пошуку: перевірка однієї роздачі."""

    queue: JobQueue
    # Несподіваний збій перевірки: сюди йде тип помилки (для логу).
    crashed: Callable[[str], None] = lambda _: None
    # Друга спроба скінчилась: мова, скільки роздач повторено, скільки з них прочиталось.
    retried: Callable[[str, int, int], None] = lambda *_: None

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Перевірка, що змінила видачу, ставить надсилання чи доповнення результату; остання — завершальне.

        Задача другої спроби (`retry`) читає лише обрану для неї роздачу з довшим лімітом.
        Довша перевірка (`long`) — лише роздачу, про яку попросила людина; вона нічого не надсилає.
        Повтор задачі готового висновку не переперевіряє.
        """
        search_id = UUID(str(payload["search_id"]))
        index = int(str(payload["index"]))
        if payload.get("long"):
            await self._long(search_id, index)
            return
        retry = bool(payload.get("retry"))
        record = await self._fresh(search_id)
        if record is None:
            return
        row = record.rows[index]
        changed = False
        if not row.check and bool(row.retry_for) is retry:
            check = await self._checked(row, RETRY_LIMIT if retry else CHECK_LIMIT)
            check = await self._counted(record, row, check)
            record, changed = await self._record(
                search_id, index, row, check, retry=retry
            )
            if record is not None and retry and not replies.is_checking(record):
                for language, tried, succeeded in summary(record):
                    self.retried(language, tried, succeeded)
        if record is None:
            return
        await self._queue_retries(record, payload.get("user_id"))
        deliver = deliver_job_of(record)
        if all(r.check for r in record.rows):
            await self.queue.enqueue(
                deliver,
                {"search_id": search_id.hex},
                unique_key=f"{deliver}:{search_id.hex}",
            )
        elif changed and record.wait_id is None:
            # Видача змінилась, а перевірки ще йдуть: результат доповнюється (лист пише лише наприкінці).
            await self.queue.enqueue(
                SEARCH_DELIVER_JOB,
                {"search_id": search_id.hex},
                unique_key=f"{SEARCH_DELIVER_JOB}:{search_id.hex}:{index}"
                + (":retry" if retry else ""),
            )

    async def _long(self, search_id: UUID, index: int) -> None:
        """Одна роздача до `LONG_LIMIT`. Прочиталась — рядок оновлено; ні — лише позначка «не вдалося»."""
        record = await self._fresh(search_id)
        if record is None or index >= len(record.rows):
            return
        row = record.rows[index]
        if row.long_check != "running":
            return  # уже зроблено: повтор задачі нічого не міняє
        check = await self._checked(row, LONG_LIMIT)
        check = await self._counted(record, row, check)
        async with self.uow() as tx:
            # Перечитуємо під замком: поруч пишуть інші перевірки.
            before = await tx.searches.get(search_id, for_update=True)
            if before is None or before.rows[index].long_check != "running":
                return
            current = before.rows[index]
            if check.analysis.verdict is Verdict.UNKNOWN:
                updated = replace(current, long_check="failed")
            else:
                updated = replace(
                    await self.check_file.apply(current, check), long_check="done"
                )
            rows = list(before.rows)
            rows[index] = updated
            await tx.searches.save(replace(before, rows=tuple(rows)))
            await tx.commit()

    async def _counted(
        self, record: SearchRecord, row: SearchRow, check: FileCheck
    ) -> FileCheck:
        """Збій каталогу чи розбору серій не заважає перевірці."""
        try:
            return await self.check_file.counted(record, row, check)
        except Exception as error:
            self.crashed(type(error).__name__)
            return check

    async def _queue_retries(self, record: SearchRecord, author: JsonValue) -> None:
        """Задача другої спроби на кожну обрану й ще не перевірену роздачу; ключ не дає задвоїти."""
        pending = [
            index
            for index, row in enumerate(record.rows)
            if row.retry_for and not row.check
        ]
        for place, index in enumerate(pending):
            await self.queue.enqueue(
                SEARCH_CHECK_JOB,
                {
                    "search_id": record.id.hex,
                    "index": index,
                    "user_id": author,
                    "retry": True,
                },
                unique_key=f"{SEARCH_CHECK_JOB}:{record.id.hex}:{index}:retry",
                run_at=check_order_of(record) + timedelta(microseconds=place),
            )

    async def _checked(self, row: SearchRow, limit: timedelta) -> FileCheck:
        """Будь-який збій — «не вдалося перевірити»: пошук іде далі."""
        try:
            return await self.check_file.execute(row, limit)
        except Exception as error:
            # Без тексту помилки: у ньому може бути лінк.
            self.crashed(type(error).__name__)
            return FileCheck(
                analysis=FileAnalysis(verdict=Verdict.UNKNOWN),
                reason="несподіваний збій",
                info_hash=row.info_hash,
            )
