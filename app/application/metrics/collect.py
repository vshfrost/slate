"""Збір метрик для `GET /metrics`."""

from dataclasses import dataclass

from application.ports.metrics import (
    AppReading,
    AppsUnavailable,
    MetricsSources,
    ServerReading,
    WatchFacts,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Metrics:
    version: str
    server: ServerReading
    apps: tuple[AppReading, ...] | None  # None — systemd нема або дані не зібрано
    systemd_ok: bool | None  # None — systemd нема: показника про нього теж нема
    watch: WatchFacts


class CollectMetrics:
    def __init__(self, sources: MetricsSources, version: str) -> None:
        self._sources = sources
        self._version = version

    def execute(self) -> Metrics:
        """Збій systemd не ламає решту: апок нема, а `systemd_ok` — `False`."""
        apps: tuple[AppReading, ...] | None = None
        systemd_ok: bool | None = None
        try:
            apps = self._sources.apps.read()
        except AppsUnavailable:
            systemd_ok = False
        else:
            systemd_ok = None if apps is None else True
        return Metrics(
            version=self._version,
            server=self._sources.server.read(),
            apps=apps,
            systemd_ok=systemd_ok,
            watch=self._sources.watch.read(),
        )
