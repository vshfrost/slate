"""Збір метрик для `GET /metrics`: джерела питаються одночасно, тож це не ядро (там asyncio заборонено)."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypeVar

from application.ports.clock import Clock
from application.ports.metrics import (
    AppReading,
    AppsUnavailable,
    DatabaseReading,
    DependencyProbe,
    DiskUsage,
    MetricsSources,
    ServerReading,
    ServiceSources,
    SourceUnavailable,
    WatchFacts,
)
from application.ports.torrents import TorrentsUnavailable
from domain.releases.ownership import DOWNLOAD_CATEGORY

# Кожне джерело має цей час на відповідь; решта чекає не довше. Завислий виклик у потоці лишається доживати сам.
BUDGET_SECONDS = 3.0

_T = TypeVar("_T")


@dataclass(frozen=True, slots=True, kw_only=True)
class DownloadsReading:
    """Скачування slate в qBittorrent: активні (ще качаються) і місце, яке займають усі торенти категорії."""

    active: int
    used_bytes: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SystemReading:
    apps: tuple[AppReading, ...] | None  # None — systemd нема або дані не зібрано
    systemd_ok: bool | None  # None — systemd нема: показника про нього теж нема
    server: ServerReading
    watch: WatchFacts


@dataclass(frozen=True, slots=True, kw_only=True)
class Metrics:
    version: str
    server: ServerReading
    apps: tuple[AppReading, ...] | None  # None — systemd нема або дані не зібрано
    systemd_ok: bool | None  # None — systemd нема: показника про нього теж нема
    watch: WatchFacts
    database: DatabaseReading | None = None  # None — база не відповіла
    dependencies: tuple[tuple[str, bool], ...] = ()
    torrserver_active: int | None = None  # None — TorrServer не віддав список роздач
    downloads: DownloadsReading | None = None
    storage: DiskUsage | None = None


class CollectMetrics:
    def __init__(
        self,
        sources: MetricsSources,
        version: str,
        services: ServiceSources,
        clock: Clock,
        *,
        budget_seconds: float = BUDGET_SECONDS,
    ) -> None:
        self._sources = sources
        self._version = version
        self._services = services
        self._clock = clock
        self._budget = budget_seconds

    async def execute(self) -> Metrics:
        """Лише читання. Джерело, що збилось чи зависло, не ламає решту: його рядків нема, а `/metrics` відповідає."""
        (
            system,
            database,
            dependencies,
            torrents,
            downloads,
            storage,
        ) = await asyncio.gather(
            asyncio.to_thread(self._system),
            self._within(self._read_database),
            asyncio.gather(*(self._probe(p) for p in self._services.dependencies)),
            self._within(self._read_torrserver),
            self._within(self._read_downloads),
            self._within(self._read_storage),
        )
        return Metrics(
            version=self._version,
            server=system.server,
            apps=system.apps,
            systemd_ok=system.systemd_ok,
            watch=system.watch,
            database=database,
            dependencies=tuple(dependencies),
            torrserver_active=torrents,
            downloads=downloads,
            storage=storage,
        )

    def _system(self) -> SystemReading:
        """Збій systemd не ламає решту: апок нема, а `systemd_ok` — `False`."""
        apps: tuple[AppReading, ...] | None = None
        systemd_ok: bool | None = None
        try:
            apps = self._sources.apps.read()
        except AppsUnavailable:
            systemd_ok = False
        else:
            systemd_ok = None if apps is None else True
        return SystemReading(
            apps=apps,
            systemd_ok=systemd_ok,
            server=self._sources.server.read(),
            watch=self._sources.watch.read(),
        )

    async def _within(self, read: Callable[[], Awaitable[_T | None]]) -> _T | None:
        """Результат читання; `None`, коли джерело збилось чи не вклалось у час."""
        try:
            return await asyncio.wait_for(read(), self._budget)
        except SourceUnavailable, TorrentsUnavailable, TimeoutError:
            return None

    async def _probe(self, probe: DependencyProbe) -> tuple[str, bool]:
        try:
            up = await asyncio.wait_for(asyncio.to_thread(probe.up), self._budget)
        except TimeoutError:
            up = False
        return probe.app, up

    async def _read_database(self) -> DatabaseReading:
        return await self._services.database.read(self._clock.now())

    async def _read_torrserver(self) -> int | None:
        return await asyncio.to_thread(self._services.torrents.count)

    async def _read_downloads(self) -> DownloadsReading | None:
        if self._services.downloads is None:
            return None
        torrents = await self._services.downloads.torrents()
        ours = [t for t in torrents if t.category == DOWNLOAD_CATEGORY]
        return DownloadsReading(
            active=sum(1 for t in ours if not t.finished),
            used_bytes=sum(t.size for t in ours),
        )

    async def _read_storage(self) -> DiskUsage | None:
        if self._services.storage is None:
            return None
        return await asyncio.to_thread(self._services.storage.usage)
