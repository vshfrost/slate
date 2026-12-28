"""Файл `.torrent` від людини: що в ньому, твір із каталогу, вибір іншого твору й стан заміру."""

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from uuid import UUID

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue
from application.ports.media import CatalogUnavailable, TitleCatalog, TitleMatch
from application.ports.torrent_files import (
    TORRENT_FILE_TTL,
    Choice,
    Stage,
    TorrentFileRecord,
    TorrentFileUnitOfWork,
)
from application.ports.torrents import Downloads, TorrentsUnavailable
from application.search.owned import OwnedLookup
from application.settings.profile import CurrentProfile
from application.torrent_file.jobs import (
    TORRENT_FILE_CLEAN_JOB,
    TORRENT_FILE_MEASURE_JOB,
)
from application.torrent_file.start import StartTorrentFile
from domain.identity.ids import UserId
from domain.releases.library import TorrentFile, library_name, release_year
from domain.releases.stream_title import WorkNames
from domain.search.releases import other_language
from domain.shared.errors import Conflict, NotFound
from domain.torrent_file.metainfo import parse_torrent
from domain.waitlist.confirm_title import sure_match

OPTIONS = 5  # стільки творів показуємо на вибір
_NOT_FOUND = "Файл .torrent не знайдено"
_FINISHED = (Stage.READY, Stage.UNMEASURED, Stage.FAILED)
_SEPARATORS = re.compile(r"[._]+")


@dataclass(frozen=True, slots=True, kw_only=True)
class TorrentFileView:
    """Те, що бачить людина й борда. Вмісту файлу й адрес трекерів тут нема."""

    id: UUID
    name: str
    size: int
    files: tuple[TorrentFile, ...]
    fits: bool  # влізе на диск
    owned: str  # «✅ вже на стрімі»; порожньо — ще не додано
    work: TitleMatch | None  # твір, який пропонуємо
    doubt: bool  # не певні: на вибір кілька творів
    options: tuple[TitleMatch, ...]
    stage: Stage
    measured_mbps: float | None
    bitrate_mbps: float | None
    advice: str
    limiter: str
    reason: str
    auto: bool
    choice: Choice | None
    note: str
    short: int | None = None  # скільки байт бракує на диску; `None` — нічого
    card: str | None = None  # id картки тайтла, коли роздача вже є; `None` — нема
    replaces: bool = False  # у твору є активна версія, яку нова замінить

    @property
    def why(self) -> str:
        """Причина поради з числами; порожньо — поради нема."""
        if not self.advice or self.measured_mbps is None:
            return ""
        parts = [f"швидкість роздачі {self.measured_mbps:.0f} Мбіт/с"]
        if self.bitrate_mbps is not None:
            parts.append(f"для перегляду потрібно {self.bitrate_mbps:.0f} Мбіт/с")
        if self.limiter == "диск":
            parts.append("не влізе на диск")
        return ", ".join(parts)


def view_of(record: TorrentFileRecord) -> TorrentFileView:
    return TorrentFileView(
        id=record.id,
        name=record.name,
        size=record.size,
        files=record.files,
        fits=record.fits,
        owned=record.owned,
        work=record.match,
        doubt=record.doubt,
        options=record.options,
        stage=record.stage,
        measured_mbps=record.measured_mbps,
        bitrate_mbps=record.bitrate_mbps,
        advice=record.advice,
        limiter=record.limiter,
        reason=record.reason,
        auto=record.auto,
        choice=record.choice,
        note=record.note,
    )


@dataclass(frozen=True, kw_only=True)
class TorrentFileDesk:
    uow: Callable[[], TorrentFileUnitOfWork]
    catalog: TitleCatalog
    owned: OwnedLookup
    downloads: Downloads
    queue: JobQueue
    clock: Clock
    ids: IdGenerator
    starter: StartTorrentFile
    profile: CurrentProfile  # скільки місця відведено скачуванням — з налаштувань

    async def receive(self, content: bytes, user_id: UserId) -> TorrentFileView:
        """Розбирає файл і одразу відповідає; замір іде задачею. `RefusedTorrent` — відмова."""
        info = parse_torrent(content)
        now = self.clock.now()
        owned = (await self.owned.snapshot()).label(info.info_hash)
        match, doubt, options = await self._propose(info.name)
        record = TorrentFileRecord(
            id=self.ids.new(),
            user_id=user_id,
            created_at=now,
            name=info.name,
            info_hash=info.info_hash,
            files=info.files,
            size=info.size,
            content=content,
            owned=owned,
            fits=await self._fits(info.size),
            match=match,
            doubt=doubt,
            options=options,
        )
        async with self.uow() as tx:
            await tx.torrent_files.save(record)
            await tx.commit()
        key = record.id.hex
        await self.queue.enqueue(
            TORRENT_FILE_MEASURE_JOB,
            {"id": key},
            unique_key=f"{TORRENT_FILE_MEASURE_JOB}:{key}",
        )
        await self.queue.enqueue(
            TORRENT_FILE_CLEAN_JOB,
            {"id": key},
            unique_key=f"{TORRENT_FILE_CLEAN_JOB}:{key}:created",
            run_at=now + TORRENT_FILE_TTL,
        )
        return await self._present(record)

    async def get(self, record_id: UUID) -> TorrentFileView:
        async with self.uow() as tx:
            record = await tx.torrent_files.get(record_id)
        if record is None:
            raise NotFound(_NOT_FOUND)
        return await self._present(record)

    async def works(self, record_id: UUID, query: str) -> tuple[TitleMatch, ...]:
        """Твори з каталогу за назвою; з них людина вибирає (`pick`). Каталог мовчить — порожньо."""
        title = " ".join(query.split())
        found: tuple[TitleMatch, ...] = ()
        if title:
            try:
                year = release_year(title)
                found = tuple(
                    (await self.catalog.candidates(title, year, other_language(title)))[
                        :OPTIONS
                    ]
                )
            except CatalogUnavailable:
                found = ()
        async with self.uow() as tx:
            record = await tx.torrent_files.get(record_id, for_update=True)
            if record is None:
                raise NotFound(_NOT_FOUND)
            await tx.torrent_files.save(replace(record, options=found))
            await tx.commit()
        return found

    async def pick(self, record_id: UUID, tmdb_id: int, kind: str) -> TorrentFileView:
        """Твір зі списку `works`; вибір іде в журнал разом з додаванням."""
        async with self.uow() as tx:
            record = await tx.torrent_files.get(record_id, for_update=True)
            if record is None:
                raise NotFound(_NOT_FOUND)
            chosen = next(
                (o for o in record.options if (o.tmdb_id, o.kind) == (tmdb_id, kind)),
                None,
            )
            if chosen is None:
                raise NotFound("Цього твору нема серед варіантів")
            if record.choice is not None:
                raise Conflict("Вибір уже зроблено")
            record = replace(record, match=chosen, doubt=False)
            await tx.torrent_files.save(record)
            await tx.commit()
        return await self._present(record)

    async def choose(self, record_id: UUID, action: str) -> TorrentFileView:
        """`stream` і `download` додають одразу й зупиняють замір; `auto` — додати за порадою після заміру."""
        if action == "auto":
            return await self._decide_for_me(record_id)
        await self.starter.execute(record_id, Choice(action))
        return await self.get(record_id)

    async def _decide_for_me(self, record_id: UUID) -> TorrentFileView:
        async with self.uow() as tx:
            record = await tx.torrent_files.get(record_id, for_update=True)
            if record is None:
                raise NotFound(_NOT_FOUND)
            if record.choice is not None or record.stage is Stage.EXPIRED:
                raise Conflict("Вибір уже зроблено або файл прибрано")
            record = replace(record, auto=True)
            await tx.torrent_files.save(record)
            await tx.commit()
        if record.stage in _FINISHED:
            # Замір уже скінчився: додати за порадою треба зараз, задачі не буде.
            await self.starter.decide_if_asked(record_id)
            return await self.get(record_id)
        return await self._present(record)

    async def _propose(
        self, name: str
    ) -> tuple[TitleMatch | None, bool, tuple[TitleMatch, ...]]:
        """(твір, чи сумнів, варіанти): певний збіг — один твір, сумнів — кілька варіантів."""
        title = " ".join(_SEPARATORS.sub(" ", library_name(WorkNames(), name)).split())
        year = release_year(name)
        try:
            found = await self.catalog.candidates(title, year, other_language(title))
        except CatalogUnavailable:
            return None, False, ()
        # Один варіант — це він; кілька без точного збігу — сумнів.
        sure = sure_match(title, year, found) or (found[0] if len(found) == 1 else None)
        if sure is not None:
            return sure, False, tuple(found[:OPTIONS])
        return None, bool(found), tuple(found[:OPTIONS])

    async def _fits(self, size: int) -> bool:
        return await self._short(size) is None

    async def _short(self, size: int) -> int | None:
        """Скільки байт бракує для скачування: понад ліміт з налаштувань чи понад вільне місце; `None` — вміщається."""
        lacking = size - (await self.profile.current()).limit_bytes
        try:
            free = await self.downloads.free_space()
        except TorrentsUnavailable:
            free = None
        if free is not None:
            lacking = max(lacking, size - free)
        return lacking if lacking > 0 else None

    async def _present(self, record: TorrentFileRecord) -> TorrentFileView:
        """Відповідь для борди: збережене й те, що рахується при читанні (місце, колекція)."""
        card, replaces = await self._collection(record)
        return replace(
            view_of(record),
            short=None if record.fits else await self._short(record.size),
            card=card,
            replaces=replaces,
        )

    async def _collection(self, record: TorrentFileRecord) -> tuple[str | None, bool]:
        """(картка тайтла, заміна): картка — коли саме ця роздача вже в колекції; заміна — коли в твору є інша активна."""
        match = record.match
        if match is None:
            return None, False
        async with self.uow() as tx:
            hashes = await tx.viewing.hashes_of_work(
                kind=match.kind, tmdb_id=match.tmdb_id
            )
            work = await tx.works.by_tmdb(match.kind, match.tmdb_id)
        owned = await self.owned.snapshot()
        active = {h for h in hashes if owned.label(h)}
        if record.info_hash in active:
            return (None if work is None else str(work.id)), False
        return None, bool(active)
