"""`GET /metrics`: стан і ресурси апок, черга задач, скачування й місце в текстовому форматі Prometheus.

Без входу, як решта API: `Host` перевіряє `LanGuard`. У відповіді лише назви апок і видів задач та числа — жодних
назв тайтлів, торентів, хешів, id, імен, шляхів, адрес чи ключів.
"""

from collections.abc import Iterator

from fastapi import FastAPI
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest
from prometheus_client.core import (
    CounterMetricFamily,
    GaugeMetricFamily,
    Metric,
)
from prometheus_client.registry import Collector

from application.metrics.apps import TORRSERVER_APP
from infrastructure.metrics.collect import CollectMetrics, Metrics


class _Exposition(Collector):
    def __init__(self, metrics: Metrics) -> None:
        self._metrics = metrics

    def collect(self) -> Iterator[Metric]:
        data = self._metrics
        info = GaugeMetricFamily("slate_build_info", "Версія slate", labels=["version"])
        info.add_metric([data.version], 1)
        yield info
        for name, help_text, value in (
            ("slate_server_cpu_cores", "Ядра процесора сервера", data.server.cpu_cores),
            (
                "slate_server_memory_total_bytes",
                "Уся оперативна пам'ять сервера",
                data.server.memory_total_bytes,
            ),
            (
                "slate_server_memory_available_bytes",
                "Доступна оперативна пам'ять сервера",
                data.server.memory_available_bytes,
            ),
        ):
            gauge = GaugeMetricFamily(name, help_text)
            gauge.add_metric([], value)
            yield gauge
        success = GaugeMetricFamily(
            "slate_collector_success",
            "Збирач віддав дані: 1 так, 0 ні",
            labels=["collector"],
        )
        if data.systemd_ok is not None:
            success.add_metric(["systemd"], 1 if data.systemd_ok else 0)
        success.add_metric(["database"], 0 if data.database is None else 1)
        yield success
        yield from self._work(data)
        if data.apps is None:
            return
        up = GaugeMetricFamily("slate_app_up", "Служба працює", labels=["app"])
        cpu = CounterMetricFamily(
            "slate_app_cpu_seconds",
            "Процесорний час служби разом із дочірніми процесами",
            labels=["app"],
        )
        memory = GaugeMetricFamily(
            "slate_app_memory_bytes",
            "Пам'ять служби: власна (anon) і файловий кеш (file)",
            labels=["app", "type"],
        )
        restarts = CounterMetricFamily(
            "slate_app_restarts",
            "Перезапуски служби: crash — підняв systemd, hang — перезапустив slate",
            labels=["app", "reason"],
        )
        traffic = {
            "disk_read": CounterMetricFamily(
                "slate_app_disk_read_bytes", "Прочитано з диска службою", labels=["app"]
            ),
            "disk_written": CounterMetricFamily(
                "slate_app_disk_written_bytes",
                "Записано на диск службою",
                labels=["app"],
            ),
            "network_receive": CounterMetricFamily(
                "slate_app_network_receive_bytes",
                "Отримано службою мережею, зокрема від інших апок усередині сервера",
                labels=["app"],
            ),
            "network_transmit": CounterMetricFamily(
                "slate_app_network_transmit_bytes",
                "Передано службою мережею, зокрема іншим апкам усередині сервера",
                labels=["app"],
            ),
        }
        last = GaugeMetricFamily(
            "slate_app_last_restart_timestamp_seconds",
            "Коли slate востаннє перезапустив завислу службу",
            labels=["app", "reason"],
        )
        for app in data.apps:
            up.add_metric([app.app], 1 if app.up else 0)
            if app.cpu_seconds is not None:
                cpu.add_metric([app.app], app.cpu_seconds)
            if app.anon_bytes is not None:
                memory.add_metric([app.app, "anon"], app.anon_bytes)
            if app.file_bytes is not None:
                memory.add_metric([app.app, "file"], app.file_bytes)
            restarts.add_metric([app.app, "crash"], app.crashes)
            for key, counted in (
                ("disk_read", app.disk_read_bytes),
                ("disk_written", app.disk_written_bytes),
                ("network_receive", app.network_receive_bytes),
                ("network_transmit", app.network_transmit_bytes),
            ):
                if counted is not None:
                    traffic[key].add_metric([app.app], counted)
        watching = any(app.app == TORRSERVER_APP for app in data.apps)
        if watching:
            restarts.add_metric([TORRSERVER_APP, "hang"], data.watch.hangs)
            if data.watch.last_hang_at is not None:
                last.add_metric(
                    [TORRSERVER_APP, "hang"], data.watch.last_hang_at.timestamp()
                )
        yield from (up, cpu, memory, *traffic.values(), restarts, last)
        if watching and data.watch.last_run_at is not None:
            run = GaugeMetricFamily(
                "slate_watchdog_last_run_timestamp_seconds",
                "Коли перевірка апки востаннє завершилася",
                labels=["app"],
            )
            run.add_metric([TORRSERVER_APP], data.watch.last_run_at.timestamp())
            yield run

    def _work(self, data: Metrics) -> Iterator[Metric]:
        """Задачі, зв'язки, скачування й місце: джерело не відповіло — його рядків нема."""
        if (database := data.database) is not None:
            jobs = GaugeMetricFamily(
                "slate_jobs", "Задачі, що ще не завершились", labels=["state"]
            )
            jobs.add_metric(["queued"], database.queued)
            jobs.add_metric(["running"], database.running)
            yield jobs
            finished = CounterMetricFamily(
                "slate_jobs_finished",
                "Завершені задачі за видом і результатом; повтор після невдалої спроби — не завершення",
                labels=["kind", "result"],
            )
            for (kind, result), count in sorted(database.finished.items()):
                finished.add_metric([kind, result], count)
            yield finished
            oldest = GaugeMetricFamily(
                "slate_jobs_oldest_due_age_seconds",
                "Скільки чекає найстаріша задача, час якої вже настав; таких нема — 0",
            )
            oldest.add_metric([], database.oldest_due_seconds)
            yield oldest
        if data.dependencies:
            reachable = GaugeMetricFamily(
                "slate_dependency_up", "Апка відповідає", labels=["app"]
            )
            for app, up in data.dependencies:
                reachable.add_metric([app], 1 if up else 0)
            yield reachable
        if data.torrserver_active is not None:
            active = GaugeMetricFamily(
                "slate_torrents_active", "Активні роздачі апки", labels=["app"]
            )
            active.add_metric([TORRSERVER_APP], data.torrserver_active)
            yield active
        if data.downloads is not None:
            downloads = GaugeMetricFamily(
                "slate_downloads_active", "Скачування slate, що ще качаються"
            )
            downloads.add_metric([], data.downloads.active)
            yield downloads
            used = GaugeMetricFamily(
                "slate_downloads_used_bytes",
                "Місце, яке займають торенти slate в qBittorrent (ліміт рахує так само)",
            )
            used.add_metric([], data.downloads.used_bytes)
            yield used
        if database is not None:
            limit = GaugeMetricFamily(
                "slate_downloads_limit_bytes", "Ліміт місця для скачувань slate"
            )
            limit.add_metric([], database.download_limit_bytes)
            yield limit
        if data.storage is not None:
            for name, help_text, value in (
                (
                    "slate_storage_size_bytes",
                    "Розмір диска теки",
                    data.storage.size_bytes,
                ),
                (
                    "slate_storage_free_bytes",
                    "Вільне місце на диску теки",
                    data.storage.free_bytes,
                ),
            ):
                storage = GaugeMetricFamily(name, help_text, labels=["storage"])
                storage.add_metric(["downloads"], value)
                yield storage


def render(metrics: Metrics) -> bytes:
    registry = CollectorRegistry(auto_describe=False)
    registry.register(_Exposition(metrics))
    return generate_latest(registry)


def install_metrics(app: FastAPI, *, collect: CollectMetrics) -> None:
    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        return Response(render(await collect.execute()), media_type=CONTENT_TYPE_LATEST)
