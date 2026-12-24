"""`GET /metrics`: стан і ресурси апок у текстовому форматі Prometheus.

Без входу, як решта API: `Host` перевіряє `LanGuard`. У відповіді лише назви апок і числа — жодних назв тайтлів,
імен, шляхів, адрес чи ключів.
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
from application.metrics.collect import CollectMetrics, Metrics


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
        if data.systemd_ok is not None:
            success = GaugeMetricFamily(
                "slate_collector_success",
                "Збирач віддав дані: 1 так, 0 ні",
                labels=["collector"],
            )
            success.add_metric(["systemd"], 1 if data.systemd_ok else 0)
            yield success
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


def render(metrics: Metrics) -> bytes:
    registry = CollectorRegistry(auto_describe=False)
    registry.register(_Exposition(metrics))
    return generate_latest(registry)


def install_metrics(app: FastAPI, *, collect: CollectMetrics) -> None:
    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:  # sync: читання systemd і файлів іде в окремому потоці
        return Response(render(collect.execute()), media_type=CONTENT_TYPE_LATEST)
