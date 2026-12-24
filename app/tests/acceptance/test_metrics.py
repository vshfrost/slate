"""Кроки для features/metrics.feature."""

import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from application.ports.metrics import MetricsSources
from bootstrap import container
from bootstrap.api import create_app
from bootstrap.settings import Settings
from infrastructure.metrics.server import ProcServer
from infrastructure.metrics.systemd import SystemdApps
from infrastructure.metrics.watch_record import JsonWatchRecord
from tests.support.metrics import FakeSystemd, parse_exposition, write_meminfo

scenarios("features/metrics.feature")

# Підключення до бази не відкривається: рушій ледачий, а /metrics її не питає.
_DATABASE_URL = "postgresql+psycopg://slate:db-password-xyz@127.0.0.1:1/slate"
_LABELS = {"app", "type", "reason", "collector", "version"}
_Labels = frozenset[tuple[str, str]]
_APP_UNITS = {
    "jellyfin": "jellyfin.service",
    "torrserver": "torrserver.service",
    "qbittorrent": "qbittorrent-nox.service",
    "prowlarr": "prowlarr.service",
    "flaresolverr": "flaresolverr.service",
    "postgres": "postgresql@17-main.service",
    "slate-api": "slate-api.service",
    "slate-worker": "slate-worker.service",
    "slate-telegram": "slate-telegram.service",
}


@dataclass
class World:
    root: Path
    systemd: FakeSystemd
    monkeypatch: pytest.MonkeyPatch
    settings: dict[str, Any] = field(default_factory=dict)
    cores: int = 2
    response: Any = None
    metrics_body: str = ""

    @property
    def meminfo(self) -> Path:
        return self.root / "meminfo"

    @property
    def record_path(self) -> Path:
        return self.root / "state" / "metrics.json"


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    built = World(root=tmp_path, systemd=FakeSystemd(tmp_path), monkeypatch=monkeypatch)
    write_meminfo(built.meminfo, total_mb=8192, available_mb=4096)
    built.record_path.parent.mkdir()
    return built


def _app(world: World) -> TestClient:
    sources = MetricsSources(
        apps=SystemdApps(
            systemctl=world.systemd.systemctl,
            booted_marker=world.systemd.marker,
            cgroup_root=world.systemd.cgroups,
        ),
        server=ProcServer(meminfo=world.meminfo, cpu_count=lambda: world.cores),
        watch=JsonWatchRecord(world.record_path),
    )
    settings = Settings(
        environment="test",
        database_url=SecretStr(_DATABASE_URL),
        **world.settings,
    )
    world.monkeypatch.setattr(container, "system_metrics", lambda: sources)
    return TestClient(create_app(settings), base_url="http://localhost")


def _scrape(world: World, host: str = "localhost") -> None:
    client = _app(world)
    world.response = client.get("/metrics", headers={"Host": host})
    world.metrics_body = world.response.text


def _metric(text: str) -> tuple[str, _Labels]:
    found = re.fullmatch(r"(\w+)(?:\{(.*)\})?", text.strip())
    assert found, text
    return found.group(1), frozenset(
        re.findall(r'(\w+)="([^"]*)"', found.group(2) or "")
    )


def _samples(world: World) -> dict[tuple[str, _Labels], float]:
    assert world.response.status_code == 200
    return parse_exposition(world.metrics_body)


def _record(world: World, writer: str, moment: str) -> None:
    record = JsonWatchRecord(world.record_path)
    at = datetime.fromisoformat(moment)
    if writer == "hang":
        record.hung(at)
    else:
        record.checked(at)


@given("на сервері є systemd")
def booted(world: World) -> None:
    world.systemd.boot()


@given("сервер без systemd")
def not_booted(world: World) -> None:
    shutil.rmtree(world.systemd.marker.parent.parent, ignore_errors=True)


@given("systemd не віддає дані про служби")
def systemd_broken(world: World) -> None:
    world.systemd.broken = True


@given(parsers.parse('служба "{unit}" працює'))
def running(world: World, unit: str) -> None:
    world.systemd.add(unit)


@given(parsers.parse('працюють служби "{units}"'))
def many_running(world: World, units: str) -> None:
    for unit in units.split(", "):
        world.systemd.add(unit)


@given(parsers.parse('служба "{unit}" увімкнена, але не працює'))
def stopped(world: World, unit: str) -> None:
    world.systemd.add(unit, active=False)


@given(parsers.parse('служба "{unit}" вимкнена'))
def disabled(world: World, unit: str) -> None:
    world.systemd.add(unit, active=False, enabled=False)


@given(
    parsers.parse(
        'служба "{unit}" разом із дочірніми процесами спалила {seconds:g} с процесора'
    )
)
def cpu_spent(world: World, unit: str, seconds: float) -> None:
    world.systemd.add(unit, cpu_seconds=seconds)


@given(
    parsers.parse(
        'служба "{unit}" тримає {anon:d} МБ власної пам\'яті і {cache:d} МБ файлового кешу'
    )
)
def memory_held(world: World, unit: str, anon: int, cache: int) -> None:
    world.systemd.add(unit, anon_mb=anon, file_mb=cache)


@given(
    parsers.parse(
        'служба "{unit}" прочитала з диска {read:d} МБ і записала {written:d} МБ'
    )
)
def disk_used(world: World, unit: str, read: int, written: int) -> None:
    world.systemd.add(unit, disk_read_mb=read, disk_written_mb=written)


@given(
    parsers.parse(
        'служба "{unit}" отримала мережею {received:d} МБ і передала {sent:d} МБ'
    )
)
def network_used(world: World, unit: str, received: int, sent: int) -> None:
    world.systemd.add(unit, received_mb=received, transmitted_mb=sent)


@given(parsers.parse('служба "{unit}" працює без обліку диска й мережі'))
def running_unaccounted(world: World, unit: str) -> None:
    world.systemd.add(unit, accounting=False)


@given(parsers.parse('slate перезапустив завислий TorrServer "{moment}"'))
def hang_recorded(world: World, moment: str) -> None:
    _record(world, "hang", moment)


@given(parsers.parse('перевірка TorrServer завершилася "{moment}"'))
def check_recorded(world: World, moment: str) -> None:
    _record(world, "check", moment)


@given(
    parsers.parse(
        "на сервері {cores:d} ядра, {total:d} МБ пам'яті, з них доступно {free:d} МБ"
    )
)
def server_resources(world: World, cores: int, total: int, free: int) -> None:
    world.cores = cores
    write_meminfo(world.meminfo, total_mb=total, available_mb=free)


@given(parsers.parse('версія slate "{version}"'))
def version(world: World, version: str) -> None:
    world.settings["version"] = version


@given("у налаштуваннях є адреса, імена й ключі сервера")
def private_settings(world: World) -> None:
    world.settings |= {
        "lan_ip": "192.168.77.5",
        "allowed_hosts": ("home-box.lan",),
        "jellyfin_api_key": SecretStr("jf-key-0123abcd"),
        "prowlarr_api_key": SecretStr("pr-key-4567efgh"),
        "qbit_password": SecretStr("qb-pass-89ijkl"),
    }


@when(parsers.parse('служба "{unit}" упала й піднялася {times:d} раз'))
def crashed(world: World, unit: str, times: int) -> None:
    world.systemd.add(unit, restarts=times)


@when("slate і сервер перезапущено")
def restarted(world: World) -> None:
    # Новий застосунок читає той самий файл: у пам'яті від попереднього нічого не лишилося.
    world.metrics_body = ""


@when(parsers.parse('запитують "{path}"'))
def request(world: World, path: str) -> None:
    assert path == "/metrics"
    _scrape(world)


@when(parsers.parse('запитують "{path}" із Host "{host}"'))
def request_with_host(world: World, path: str, host: str) -> None:
    assert path == "/metrics"
    _scrape(world, host)


@then(parsers.parse("відповідь {code:d}"))
def status(world: World, code: int) -> None:
    assert world.response.status_code == code


@then("відповідь у текстовому форматі Prometheus")
def prometheus_format(world: World) -> None:
    content_type = world.response.headers["content-type"]
    assert content_type.startswith("text/plain")
    assert "# TYPE slate_app_up gauge" in world.metrics_body


@then(parsers.parse('метрика {metric} дорівнює часу "{moment}"'))
def metric_is_time(world: World, metric: str, moment: str) -> None:
    got = _samples(world).get(_metric(metric))
    assert got == datetime.fromisoformat(moment).timestamp()


@then(parsers.parse("метрика {metric} дорівнює {value:g}"))
def metric_equals(world: World, metric: str, value: float) -> None:
    assert _samples(world).get(_metric(metric)) == value


@then(parsers.parse('рядків про апку "{app}" нема'))
def no_rows_for_app(world: World, app: str) -> None:
    assert not [key for key in _samples(world) if ("app", app) in key[1]]


@then(parsers.parse('метрики {name} про апку "{app}" нема'))
def no_metric_for_app(world: World, name: str, app: str) -> None:
    assert not [
        key for key in _samples(world) if key[0] == name and ("app", app) in key[1]
    ]


_ACCOUNTING = (
    "slate_app_disk_read_bytes_total",
    "slate_app_disk_written_bytes_total",
    "slate_app_network_receive_bytes_total",
    "slate_app_network_transmit_bytes_total",
)


@then(parsers.parse('метрик диска й мережі про апку "{app}" нема'))
def no_accounting_for_app(world: World, app: str) -> None:
    assert not [
        key
        for key in _samples(world)
        if key[0] in _ACCOUNTING and ("app", app) in key[1]
    ]


@then(parsers.parse('диск і мережу видно для апок "{apps}"'))
def accounting_for_apps(world: World, apps: str) -> None:
    samples = _samples(world)
    for name in _ACCOUNTING:
        got = {dict(key[1])["app"] for key in samples if key[0] == name}
        assert got == set(apps.split(", ")), name


@then("рядків про апки нема")
def no_app_rows(world: World) -> None:
    assert not [key for key in _samples(world) if "app" in dict(key[1])]


@then("метрики slate_collector_success нема")
def no_collector_row(world: World) -> None:
    assert not [key for key in _samples(world) if key[0] == "slate_collector_success"]


@then("є метрики сервера і версії")
def server_rows(world: World) -> None:
    names = {key[0] for key in _samples(world)}
    assert {
        "slate_server_cpu_cores",
        "slate_server_memory_total_bytes",
        "slate_server_memory_available_bytes",
        "slate_build_info",
    } <= names


@then(parsers.parse('є апки "{apps}"'))
def apps_present(world: World, apps: str) -> None:
    got = {dict(key[1])["app"] for key in _samples(world) if key[0] == "slate_app_up"}
    assert got == set(apps.split(", "))
    assert got == set(_APP_UNITS)


@then("у відповіді нема нічого з налаштувань і шляхів тесту")
def nothing_private(world: World) -> None:
    body = world.metrics_body
    for secret in (
        "192.168.77.5",
        "home-box.lan",
        "jf-key-0123abcd",
        "pr-key-4567efgh",
        "qb-pass-89ijkl",
        "db-password-xyz",
        "127.0.0.1",
        str(world.root),
        "/system.slice",
        "/sys/fs/cgroup",
    ):
        assert secret not in body


@then("мітки у відповіді лише з переліку: app, type, reason, collector, version")
def only_known_labels(world: World) -> None:
    used = {name for key in _samples(world) for name, _ in key[1]}
    assert used
    assert used <= _LABELS
