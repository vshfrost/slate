"""Задача, що чекає кінця скачування й каже про це в чат.

Кожна перевірка запам'ятовує пікову швидкість скачування в задачі; по кінці чи по зникненні торента
вона йде в запис журналу разом із тривалістю (від додавання, тож перезапуск її не збиває).

Помилка, зниклі файли чи зависання (`domain/releases/download_problem.py`) — одне сповіщення на нову проблему:
задача пам'ятає, про яку вже сказала (`problem`), і скидає це, коли скачування відновилось. qBittorrent
не відповів — нічого не міняється: скачування помилковим не стає.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import timedelta

from application.download import replies
from application.one_version import OneVersion
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import MediaServer, MediaServerUnavailable
from application.ports.messenger import Messenger, Subject, SubjectKind
from application.ports.torrents import Downloads, TorrentsUnavailable
from application.ports.viewing import ViewingUnitOfWork
from application.remux.run import AutoRemux
from application.waitlist.auto_done import AutoDone, Outcome
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.releases.download_problem import Problem
from domain.releases.ownership import DOWNLOAD_CATEGORY
from domain.viewing.download_result import MEGA, finished, unfinished

READY_JOB = "download_ready"
CHECK_EVERY = timedelta(seconds=30)


def ready_payload(
    info_hash: str,
    view_id: str,
    title: str,
    user_id: str | None = None,
    channel: Channel | None = None,
) -> tuple[str, dict[str, JsonValue]]:
    """Вид і дані першої задачі очікування."""
    payload: dict[str, JsonValue] = {
        "info_hash": info_hash,
        "view_id": view_id,
        "title": title,
        "step": 0,
        "user_id": user_id,
        "peak": None,
        "problem": None,
    }
    if channel is not None:
        payload["channel"] = channel.value
    return READY_JOB, payload


@dataclass(frozen=True, kw_only=True)
class WatchDownload:
    downloads: Downloads
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    media_server: MediaServer
    viewing: Callable[[], ViewingUnitOfWork]
    remux: AutoRemux | None = None
    one_version: OneVersion | None = None  # без нього стрім скачане не замінюється
    activation: AutoDone | None = None  # без нього скачане з листа версією не стає
    check_every: timedelta = CHECK_EVERY

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Прибраний торент більше не чекають."""
        try:
            torrents = await self.downloads.torrents()
        except TorrentsUnavailable:
            await self._again(payload)
            return
        torrent = next(
            (
                t
                for t in torrents
                if t.info_hash == payload["info_hash"]
                and t.category == DOWNLOAD_CATEGORY
            ),
            None,
        )
        peak = _peak(payload, None if torrent is None else torrent.speed)
        if torrent is None:
            await self._record(str(payload["info_hash"]), peak)
            if self.activation is not None:
                await self.activation.lost(payload)
            return
        problem = torrent.problem
        if problem is not None:
            # Скачане, чиї файли зникли, не «завершено»: чекаємо далі, може, файли повернуться.
            await self._stopped(payload, torrent.name, problem)
            await self._again({**payload, "peak": peak, "problem": problem.value})
            return
        if torrent.progress < 1:
            await self._again({**payload, "peak": peak, "problem": None})
            return
        if self.activation is not None:
            outcome = await self.activation.activate(payload, torrent)
            if outcome is Outcome.LATER:
                await self._again({**payload, "peak": peak, "problem": None})
                return
            if outcome is Outcome.DROPPED:
                return
        await self._record(torrent.info_hash, peak, size=torrent.size)
        if self.remux is not None:
            await self.remux.request(
                torrent.info_hash,
                str(payload["view_id"]),
                str(payload["title"]),
                payload.get("user_id"),
            )
        try:
            await self.media_server.refresh()
            refreshed = True
        except MediaServerUnavailable:
            refreshed = False
        if self.one_version is not None:
            # Скачане на місці й читається: стрім того самого твору, який воно покриває, прибирається.
            await self.one_version.after_download(torrent.info_hash)
        # Задача, поставлена до появи авторів, його не має.
        author = payload.get("user_id")
        board = Channel.parse(payload.get("channel")) is Channel.BOARD
        await self.messenger.send(
            replace(
                replies.ready(
                    str(payload["title"]),
                    refreshed=refreshed,
                    # За бордою міг бути хтось інший, ніж автор дії: у чат без тегу.
                    mention=None
                    if author is None or board
                    else UserId.parse(str(author)),
                ),
                subject=Subject(SubjectKind.RECORD, str(payload["view_id"])),
            )
        )

    async def _stopped(
        self, payload: Mapping[str, JsonValue], name: str, problem: Problem
    ) -> None:
        """Одне сповіщення на нову проблему; та сама, про яку вже сказано, мовчить."""
        if payload.get("problem") == problem.value:
            return
        author = payload.get("user_id")
        board = Channel.parse(payload.get("channel")) is Channel.BOARD
        await self.messenger.send(
            replace(
                replies.stopped(
                    str(payload["title"]) or name,
                    problem,
                    mention=None
                    if author is None or board
                    else UserId.parse(str(author)),
                ),
                subject=Subject(SubjectKind.RECORD, str(payload["view_id"])),
            )
        )

    async def _record(
        self, info_hash: str, peak: float | None, *, size: int | None = None
    ) -> None:
        """Кінець скачування в журнал; `size` нема — торент прибрали до завершення."""
        now = self.clock.now()
        async with self.viewing() as tx:
            for download in await tx.viewing.unfinished_downloads(info_hash):
                result = (
                    unfinished(peak)
                    if size is None
                    else finished(download.started_at, now, size or download.size, peak)
                )
                await tx.viewing.finish_download(download.view_id, result)
            await tx.commit()

    async def _again(self, payload: Mapping[str, JsonValue]) -> None:
        step = int(str(payload["step"])) + 1
        await self.queue.enqueue(
            READY_JOB,
            {**payload, "step": step},
            unique_key=f"ready:{payload['view_id']}:{step}",
            run_at=self.clock.now() + self.check_every,
        )


def _peak(payload: Mapping[str, JsonValue], speed: int | None) -> float | None:
    """Найбільша швидкість за перевірки, Мбіт/с; `None` — швидкості ще не бачили."""
    seen = payload.get("peak")
    peak = None if seen is None else float(str(seen))
    if speed is None or speed <= 0:
        return peak
    now = speed * 8 / MEGA
    return now if peak is None else max(peak, now)
