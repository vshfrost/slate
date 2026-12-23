"""Авторемукс скачаного: задача аналізу → ffmpeg у тимчасовий файл → атомарна заміна.

Торент зупиняється лише перед самою заміною: доти qBittorrent читає цілий оригінал.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import timedelta

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import MediaServer, MediaServerUnavailable
from application.ports.messenger import Messenger
from application.ports.probe import FileProbe, ProbeFailed
from application.ports.remux import MediaFiles, Remux, RemuxFailed, RemuxUnitOfWork
from application.ports.torrents import Downloads, DownloadTorrent, TorrentsUnavailable
from application.remux import replies
from application.settings.desk import CurrentSettings
from domain.releases.file_check import FileAnalysis, analyze
from domain.releases.ownership import DOWNLOAD_CATEGORY
from domain.releases.remux import (
    Plan,
    RemuxState,
    main_video,
    plan,
    required_bytes,
    result_problem,
)

REMUX_JOB = "remux"
RETRY_EVERY = timedelta(minutes=5)
PROBE_SECONDS = 600.0  # вибірка пакетів із великого файлу на зайнятому диску
MAX_ATTEMPTS = 3  # стільки обривів поспіль — і далі не пробуємо


class _Deferred(Exception):
    """Не зараз: задача повториться. Оригінал цілий."""

    def __init__(self, reason: str, *, tell: bool = False) -> None:
        super().__init__(reason)
        self.tell = tell


class _Removed(Exception):
    """Скачування вже прибрали: файл не чіпаємо й мовчимо."""


@dataclass(frozen=True, kw_only=True)
class AutoRemux:
    remuxes: Callable[[], RemuxUnitOfWork]
    downloads: Downloads
    files: MediaFiles
    probe: FileProbe
    media_server: MediaServer
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    settings: CurrentSettings

    async def expect(self, info_hash: str) -> None:
        """Скачування почалось: після 100% буде аналіз. Авторемукс вимкнено — нічого не чекаємо."""
        if not (await self.settings.current()).remux:
            return
        await self._save(Remux(info_hash=info_hash, state=RemuxState.WAITING))

    async def request(
        self, info_hash: str, view_id: str, title: str, user_id: JsonValue = None
    ) -> None:
        """Докачалось: ставить задачу аналізу. Повтор стану наявного запису не чіпає.

        Авторемукс вимкнено: нове скачане не чіпаємо, а те, що вже мало запис, доходить до кінця.
        """
        async with self.remuxes() as tx:
            record = await tx.remuxes.get(info_hash)
        if record is None:
            if not (await self.settings.current()).remux:
                return
            await self.expect(info_hash)
        await self._enqueue(
            {
                "info_hash": info_hash,
                "view_id": view_id,
                "title": title,
                "step": 0,
                "user_id": user_id,
            }
        )

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Повтор після збою безпечний: готовий файл аналіз уже не вважає поганим."""
        info_hash, title = str(payload["info_hash"]), str(payload["title"])
        async with self.remuxes() as tx:
            record = await tx.remuxes.get(info_hash)
        record = record or Remux(info_hash=info_hash, state=RemuxState.WAITING)
        if record.attempts >= MAX_ATTEMPTS:
            await self._fail(record, title, replies.INTERRUPTED)
            return
        record = replace(record, attempts=record.attempts + 1)
        try:
            await self._handle(record, title)
        except _Removed:
            return
        except _Deferred as deferred:
            await self._defer(payload, record, deferred)
        except (RemuxFailed, ProbeFailed) as error:
            await self._fail(record, title, str(error))

    async def _handle(self, record: Remux, title: str) -> None:
        torrent = await self._torrent(record.info_hash)
        if not torrent.finished:
            raise _Deferred(replies.NOT_SETTLED)
        record = await self._state(record, RemuxState.ANALYZING)
        videos = await self.files.videos(torrent.content_path)
        main = main_video(videos)
        if main.path is None:
            if main.several:
                await self._finish(record, RemuxState.SKIPPED, replies.SEVERAL)
            else:
                await self._finish(record, RemuxState.CLEAN)
            return
        before = await self._analyze(main.path)
        current = await self.settings.current()
        # Без ремуксу немає й перетворення Dolby Vision.
        wanted = plan(
            before, dv_enabled=current.remux and current.remux_dv, path=main.path
        )
        if not (wanted.remux or wanted.dv):
            await self._finish(record, RemuxState.CLEAN)
            return
        dv, note = await self._room(main.path, dict(videos)[main.path], wanted)
        if not (wanted.remux or dv):
            await self._fail(record, title, f"DV не вдалося: {note}")
            return
        await self._ensure_not_watched(main.path)
        record = await self._state(record, RemuxState.REMUXING)
        if dv:
            try:
                await self._rewrite(record, main.path, before, dv=True)
            except (RemuxFailed, ProbeFailed) as error:
                dv, note = False, str(error)
                if not wanted.remux:
                    await self._fail(record, title, f"DV не вдалося: {note}")
                    return
        if not dv:
            await self._rewrite(record, main.path, before, dv=False)
        await self._done(record, title, dv=dv, dv_note=note)

    async def _room(self, path: str, size: int, wanted: Plan) -> tuple[bool, str]:
        """Чи робити DV (і чому ні); місця нема й на звичайний ремукс — відкласти."""
        dv, note = wanted.dv, ""
        free = await self.files.free_space(path)
        if dv and not self.files.has_dovi_tool():
            dv, note = False, "dovi_tool не знайдено"
        elif dv and free < required_bytes(size, dv=True):
            dv, note = False, "мало місця для DV"
        needed = required_bytes(size, dv=dv)
        if (wanted.remux or dv) and free < needed:
            raise _Deferred(replies.no_space(free, needed), tell=True)
        return dv, note

    async def _done(self, record: Remux, title: str, *, dv: bool, dv_note: str) -> None:
        await self._finish(record, RemuxState.DONE)
        lines = [title]
        if dv:
            lines.append(replies.DV_DONE)
        elif dv_note:
            lines.append(f"HDR10: DV не вдалося: {dv_note}")
        try:
            await self.media_server.refresh()
        except MediaServerUnavailable:
            lines.append("Jellyfin не відповідає: побачить зміни при скануванні")
        await self.messenger.send(replies.message(replies.DONE_TITLE, "\n".join(lines)))

    async def _rewrite(
        self, record: Remux, path: str, before: FileAnalysis, *, dv: bool
    ) -> None:
        """Тимчасовий файл → перевірка → заміна. За будь-якої невдачі оригінал цілий."""
        temporary = await (
            self.files.convert_dv(path, before.frame_rate)
            if dv
            else self.files.remux(path)
        )
        try:
            problem = result_problem(before, await self._analyze(temporary), dv=dv)
            if problem:
                raise RemuxFailed(problem)
            # Поки йшов ffmpeg, фільм могли відкрити чи прибрати.
            await self._ensure_not_watched(path)
            await self._torrent(record.info_hash)
            try:
                await self.downloads.stop(record.info_hash)
            except TorrentsUnavailable:
                raise _Deferred(replies.QBIT_DOWN) from None
            await self.files.replace(temporary, path)
        finally:
            await self.files.discard(temporary)

    async def _analyze(self, path: str) -> FileAnalysis:
        data = await self.probe.probe(path, PROBE_SECONDS)
        return analyze(
            data.info,
            moov_at_end=data.moov_at_end,
            interleave_gap=data.interleave_gap,
        )

    async def _torrent(self, info_hash: str) -> DownloadTorrent:
        try:
            torrents = await self.downloads.torrents()
        except TorrentsUnavailable:
            raise _Deferred(replies.QBIT_DOWN) from None
        for torrent in torrents:
            if torrent.info_hash == info_hash and torrent.category == DOWNLOAD_CATEGORY:
                return torrent
        raise _Removed

    async def _ensure_not_watched(self, path: str) -> None:
        try:
            playing = await self.media_server.is_playing(path.rsplit("/", 1)[-1])
        except MediaServerUnavailable:
            raise _Deferred(replies.JELLYFIN_DOWN) from None
        if playing:
            raise _Deferred(replies.WATCHED)

    async def _defer(
        self, payload: Mapping[str, JsonValue], record: Remux, deferred: _Deferred
    ) -> None:
        reason = str(deferred)
        told = record.told
        if deferred.tell and told != RemuxState.DEFERRED:
            title = f"{payload['title']}\n{reason}"
            await self.messenger.send(replies.message(replies.DEFERRED_TITLE, title))
            told = RemuxState.DEFERRED
        await self._save(
            replace(
                record,
                state=RemuxState.DEFERRED,
                note=reason,
                attempts=0,
                told=told,
            )
        )
        step = int(str(payload["step"])) + 1
        await self._enqueue({**payload, "step": step}, delay=RETRY_EVERY)

    async def _fail(self, record: Remux, title: str, reason: str) -> None:
        await self._finish(record, RemuxState.FAILED, reason)
        await self.messenger.send(
            replies.message(replies.FAILED_TITLE, f"{title}\n{reason}")
        )

    async def _enqueue(
        self, payload: Mapping[str, JsonValue], delay: timedelta = timedelta()
    ) -> None:
        await self.queue.enqueue(
            REMUX_JOB,
            payload,
            unique_key=f"remux:{payload['view_id']}:{payload['step']}",
            run_at=self.clock.now() + delay,
        )

    async def _state(self, record: Remux, state: RemuxState) -> Remux:
        record = replace(record, state=state, note="")
        await self._save(record)
        return record

    async def _finish(self, record: Remux, state: RemuxState, note: str = "") -> None:
        """Остаточний стан: його ж бачить журнал (`views.remux_result`)."""
        async with self.remuxes() as tx:
            await tx.remuxes.save(replace(record, state=state, note=note, attempts=0))
            await tx.viewing.set_remux_result(record.info_hash, state.value)
            await tx.commit()

    async def _save(self, record: Remux) -> None:
        async with self.remuxes() as tx:
            await tx.remuxes.save(record)
            await tx.commit()
