"""Кроки для features/metrics.feature."""

import json
import re
import shutil
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.testclient import TestClient

from application.ports.metrics import DiskUsage, MetricsSources
from application.ports.torrents import DownloadTorrent
from bootstrap import container
from bootstrap.api import create_app
from bootstrap.settings import Settings
from infrastructure.clock import SystemClock
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.metrics.server import ProcServer
from infrastructure.metrics.systemd import SystemdApps
from infrastructure.metrics.watch_record import JsonWatchRecord
from tests.support.clock import FakeClock
from tests.support.metrics import (
    FakeServices,
    FakeSystemd,
    parse_exposition,
    write_meminfo,
)

scenarios("features/metrics.feature")

_LABELS = {"app", "type", "reason", "collector", "version", "state", "kind", "result"}
_LABELS |= {"storage"}
_GB = 1024**3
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
    database_url: str
    portal: BlockingPortal
    engine: AsyncEngine
    clock: FakeClock
    services: FakeServices = field(default_factory=FakeServices)
    settings: dict[str, Any] = field(default_factory=dict)
    cores: int = 2
    response: Any = None
    metrics_body: str = ""
    elapsed: float = 0.0
    database_before: dict[str, list[Any]] = field(default_factory=dict)

    @property
    def meminfo(self) -> Path:
        return self.root / "meminfo"

    @property
    def record_path(self) -> Path:
        return self.root / "state" / "metrics.json"


@pytest.fixture
def world(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    portal: BlockingPortal,
    engine: AsyncEngine,
    clock: FakeClock,
) -> Iterator[World]:
    built = World(
        root=tmp_path,
        systemd=FakeSystemd(tmp_path),
        monkeypatch=monkeypatch,
        database_url=database_url,
        portal=portal,
        engine=engine,
        clock=clock,
    )
    write_meminfo(built.meminfo, total_mb=8192, available_mb=4096)
    built.record_path.parent.mkdir()
    yield built
    built.services.release.set()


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
        database_url=SecretStr(world.database_url),
        **world.settings,
    )
    world.monkeypatch.setattr(container, "system_metrics", lambda: sources)
    world.monkeypatch.setattr(SystemClock, "now", lambda _: world.clock.now())
    world.services.install(world.monkeypatch)
    return TestClient(create_app(settings), base_url="http://localhost")


def _scrape(world: World, host: str = "localhost") -> None:
    with _app(world) as client:
        started = time.monotonic()
        world.response = client.get("/metrics", headers={"Host": host})
        world.elapsed = time.monotonic() - started
        # Завислі виклики відпускаються до закриття циклу подій: він чекає на їхні потоки.
        world.services.release.set()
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


@given(
    parsers.parse(
        'служба "{unit}" прочитала з диска {read:d} МБ, а мережу systemd віддає як [no data]'
    )
)
def network_no_data(world: World, unit: str, read: int) -> None:
    world.systemd.add(unit, disk_read_mb=read, network_no_data=True)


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
    # Рядки про служби systemd; зв'язки й роздачі (slate_dependency_up) від systemd не залежать.
    assert not [
        key
        for key in _samples(world)
        if key[0].startswith("slate_app_") and "app" in dict(key[1])
    ]


@then("метрики slate_collector_success для збирача systemd нема")
def no_collector_row(world: World) -> None:
    assert not [
        key
        for key in _samples(world)
        if key[0] == "slate_collector_success" and ("collector", "systemd") in key[1]
    ]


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
        world.database_url,
        f":{urlsplit(world.database_url).password}@",
        "127.0.0.1",
        str(world.root),
        "/system.slice",
        "/sys/fs/cgroup",
    ):
        assert secret not in body


@then(
    "мітки у відповіді лише з переліку: app, type, reason, collector, version, state, kind, result, storage"
)
def only_known_labels(world: World) -> None:
    used = {name for key in _samples(world) for name, _ in key[1]}
    assert used
    assert used <= _LABELS


# Задачі, зв'язки, скачування й місце

_KEY_OF = {
    "jellyfin": "jellyfin_api_key",
    "prowlarr": "prowlarr_api_key",
    "qbittorrent": "qbit_password",
}


def _insert_job(
    world: World, kind: str, state: str, run_in: timedelta = timedelta(0)
) -> None:
    now = world.clock.now()

    async def insert() -> None:
        async with world.engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO jobs (kind, payload, state, run_at, created_at) "
                    "VALUES (:kind, CAST(:payload AS jsonb), :state, :run_at, :now)"
                ),
                {
                    "kind": kind,
                    "payload": '{"title": "Секретний фільм"}',
                    "state": state,
                    "run_at": now + run_in,
                    "now": now,
                },
            )

    world.portal.call(insert)


def _queue(world: World) -> PostgresJobQueue:
    return PostgresJobQueue(world.engine, world.clock)


def _finish(world: World, kind: str, result: str) -> None:
    queue = _queue(world)

    async def work() -> None:
        await queue.enqueue(kind, {})
        job = await queue.claim("worker")
        assert job is not None
        if result == "succeeded":
            await queue.complete(job.id, attempt=job.attempts)
        else:
            await queue.fail(
                job.id,
                "зовнішній сервіс недоступний",
                attempt=job.attempts,
                retry_at=None,
            )

    world.portal.call(work)


@given(parsers.parse('у черзі {count:d} задачі "{kind}", час яких настав'))
def due_jobs(world: World, count: int, kind: str) -> None:
    for _ in range(count):
        _insert_job(world, kind, "queued")


@given(parsers.parse('у роботі {count:d} задачі "{kind}"'))
def running_jobs(world: World, count: int, kind: str) -> None:
    for _ in range(count):
        _insert_job(world, kind, "running")


@given(parsers.parse('у черзі задача "{kind}", час якої настав {seconds:d} с тому'))
def overdue_job(world: World, kind: str, seconds: int) -> None:
    _insert_job(world, kind, "queued", -timedelta(seconds=seconds))


@given(parsers.parse('у черзі задача "{kind}", час якої настане за {minutes:d} хв'))
def future_job(world: World, kind: str, minutes: int) -> None:
    _insert_job(world, kind, "queued", timedelta(minutes=minutes))


@given(parsers.parse('задача "{kind}" завершилась успішно'))
def succeeded_job(world: World, kind: str) -> None:
    _finish(world, kind, "succeeded")


@given(parsers.parse('задача "{kind}" провалилась остаточно'))
def failed_job(world: World, kind: str) -> None:
    _finish(world, kind, "failed")


@given(parsers.parse('задача "{kind}" провалилась і чекає повтору'))
def retried_job(world: World, kind: str) -> None:
    queue = _queue(world)

    async def work() -> None:
        await queue.enqueue(kind, {})
        job = await queue.claim("worker")
        assert job is not None
        retry_at = world.clock.now() + timedelta(minutes=1)
        await queue.fail(
            job.id,
            "зовнішній сервіс недоступний",
            attempt=job.attempts,
            retry_at=retry_at,
        )

    world.portal.call(work)


@given("база не відповідає")
def database_down(world: World) -> None:
    # Той самий сервер і порт, але бази нема: Postgres відмовляє, а не мережа тесту.
    world.database_url = world.database_url.rsplit("/", 1)[0] + "/missing"


@given(parsers.parse('налаштовано апки "{apps}"'))
def configured(world: World, apps: str) -> None:
    for app in apps.split(", "):
        world.settings[_KEY_OF[app]] = SecretStr("secret-0123456789")


@given(parsers.parse('апка "{app}" не відповідає'))
def app_down(world: World, app: str) -> None:
    world.services.down.add(app)


@given(parsers.parse('апки "{apps}" зависли'))
def apps_hung(world: World, apps: str) -> None:
    world.services.hung |= set(apps.split(", "))


@given(parsers.parse("у TorrServer {count:d} активних роздач"))
def torrserver_active(world: World, count: int) -> None:
    world.services.active = count


@given("TorrServer не віддає список роздач")
def torrserver_list_down(world: World) -> None:
    world.services.active = None


def _torrent(
    world: World,
    *,
    name: str,
    info_hash: str,
    category: str,
    size_gb: int,
    finished: bool,
) -> None:
    world.services.torrents.append(
        DownloadTorrent(
            info_hash=info_hash,
            name=name,
            category=category,
            progress=1.0 if finished else 0.3,
            size=size_gb * _GB,
            amount_left=0 if finished else size_gb * _GB // 2,
            speed=0 if finished else 1000,
            eta=None,
            finished=finished,
        )
    )


@given(
    parsers.parse(
        'у qBittorrent скачується торент категорії "{category}" на {size:d} ГБ'
    )
)
def downloading(world: World, category: str, size: int) -> None:
    index = len(world.services.torrents)
    _torrent(
        world,
        name=f"Торент {index}",
        info_hash=f"{index:040x}",
        category=category,
        size_gb=size,
        finished=False,
    )


@given(
    parsers.parse('у qBittorrent скачаний торент категорії "{category}" на {size:d} ГБ')
)
def downloaded(world: World, category: str, size: int) -> None:
    index = len(world.services.torrents)
    _torrent(
        world,
        name=f"Торент {index}",
        info_hash=f"{index:040x}",
        category=category,
        size_gb=size,
        finished=True,
    )


@given(parsers.parse('у qBittorrent скачується "{name}" з хешем "{info_hash}"'))
def downloading_named(world: World, name: str, info_hash: str) -> None:
    _torrent(
        world,
        name=name,
        info_hash=info_hash,
        category="slate",
        size_gb=5,
        finished=False,
    )


@given(parsers.parse("ліміт скачувань {limit:d} ГБ"))
def download_limit(world: World, limit: int) -> None:
    world.portal.call(_save_limit, world, limit)


async def _save_limit(world: World, limit: int) -> None:
    async with world.engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO settings (key, value, changed_at) "
                "VALUES ('download_limit_gb', CAST(:value AS jsonb), :now)"
            ),
            {"value": str(limit), "now": world.clock.now()},
        )


@given(parsers.parse("тека скачувань {size:d} ГБ, вільно {free:d} ГБ"))
def downloads_folder(world: World, size: int, free: int) -> None:
    world.settings["downloads_dir"] = str(world.root / "downloads")
    world.services.disk = DiskUsage(size_bytes=size * _GB, free_bytes=free * _GB)


@given("тека скачувань є на диску")
def real_downloads_folder(world: World) -> None:
    folder = world.root / "downloads"
    folder.mkdir()
    world.settings["downloads_dir"] = str(folder)


@given("запам'ятано, що лежить у базі")
def remember_database(world: World) -> None:
    world.database_before = world.portal.call(_database_rows, world)


async def _database_rows(world: World) -> dict[str, list[Any]]:
    async with world.engine.connect() as conn:
        return {
            table: [
                tuple(row)
                for row in await conn.execute(
                    text(f"SELECT * FROM {table} ORDER BY 1")  # noqa: S608 — імена таблиць тут же
                )
            ]
            for table in ("jobs", "settings")
        }


@when(parsers.parse('запитують "{path}" {times:d} рази раз на 15 секунд'))
def request_repeatedly(world: World, path: str, times: int) -> None:
    assert path == "/metrics"
    for _ in range(times):
        _scrape(world)
        world.clock.advance(timedelta(seconds=15))


@then(parsers.parse("метрик {name} немає"))
def no_metric(world: World, name: str) -> None:
    assert not [key for key in _samples(world) if key[0] == name]


@then(parsers.parse("метрики {name} нема або вона дорівнює 0"))
def no_metric_or_zero(world: World, name: str) -> None:
    assert not [
        value for key, value in _samples(world).items() if key[0] == name and value
    ]


@then(parsers.parse("відповідь прийшла менше ніж за {seconds:d} с"))
def answered_quickly(world: World, seconds: int) -> None:
    assert world.elapsed < seconds


@then("в базі нічого не змінилось")
def database_unchanged(world: World) -> None:
    assert world.database_before
    assert world.portal.call(_database_rows, world) == world.database_before


@then("у відповіді нема назви торента, хеша, назви з задачі й id задачі")
def no_titles_hashes_ids(world: World) -> None:
    job_id = world.portal.call(_job_id, world)
    body = world.metrics_body
    for private in (
        "Секретний фільм",
        "0123456789abcdef",
        job_id,
        job_id.replace("-", ""),
    ):
        assert private not in body


async def _job_id(world: World) -> str:
    async with world.engine.connect() as conn:
        return str(
            (await conn.execute(text("SELECT id FROM jobs LIMIT 1"))).scalar_one()
        )


@then("тека скачувань видно за місцем і вільним місцем")
def real_folder_measured(world: World) -> None:
    samples = _samples(world)
    labels = frozenset({("storage", "downloads")})
    size = samples.get(("slate_storage_size_bytes", labels))
    free = samples.get(("slate_storage_free_bytes", labels))
    assert size is not None
    assert free is not None
    assert 0 < free <= size


# Дашборд і правила сповіщень

_MONITORING = Path(__file__).resolve().parents[3] / "infra" / "monitoring"
_METRIC_NAME = re.compile(r"\bslate_[a-z_]+")
_SELECTOR = re.compile(r"\b(slate_[a-z_]+)\{([^}]*)\}")
_LABEL_NAME = re.compile(r"(\w+)\s*(?:=~|!~|!=|=)")


def _asset(name: str) -> str:
    path = _MONITORING / name
    assert path.is_file(), f"нема {path}"
    return path.read_text(encoding="utf-8")


def _dashboard() -> dict[str, Any]:
    loaded = json.loads(_asset("slate-dashboard.json"))
    assert isinstance(loaded, dict)
    return loaded


def _panels(items: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    for panel in items:
        yield panel
        yield from _panels(panel.get("panels", []))


def _expressions() -> list[str]:
    found = [
        target["expr"]
        for panel in _panels(_dashboard().get("panels", []))
        for target in panel.get("targets", [])
    ]
    found += re.findall(r"^\s*expr:\s*(.+)$", _asset("slate-alerts.yml"), re.MULTILINE)
    return found


@then("кожна метрика з дашборда й правил сповіщень є у відповіді")
def monitoring_metrics_exist(world: World) -> None:
    exposed = {name for name, _ in _samples(world)}
    used = set(_METRIC_NAME.findall(_asset("slate-dashboard.json")))
    used |= set(_METRIC_NAME.findall(_asset("slate-alerts.yml")))
    assert used
    assert used <= exposed, sorted(used - exposed)


@then("кожен вибір за мітками в дашборді й правилах відповідає міткам метрики")
def monitoring_labels_exist(world: World) -> None:
    labels: dict[str, set[str]] = {}
    for name, key in _samples(world):
        labels.setdefault(name, set()).update(label for label, _ in key)
    checked = 0
    for expr in _expressions():
        for name, selector in _SELECTOR.findall(expr):
            for label in _LABEL_NAME.findall(selector):
                assert label in labels[name], (name, label)
                checked += 1
    assert checked


@then('дашборд має змінні "datasource" і "app"')
def dashboard_variables(world: World) -> None:
    variables = {
        item["name"]: item
        for item in _dashboard().get("templating", {}).get("list", [])
    }
    assert variables["datasource"]["type"] == "datasource"
    assert variables["datasource"]["query"] == "prometheus"
    assert variables["app"]["type"] == "query"
    assert "slate_app_up" in str(variables["app"]["query"])


@then("кожен запит дашборда про апку обмежений вибраною апкою")
def dashboard_filters_by_app(world: World) -> None:
    exprs = [
        target["expr"]
        for panel in _panels(_dashboard().get("panels", []))
        for target in panel.get("targets", [])
    ]
    per_app = [expr for expr in exprs if "slate_app_" in expr]
    assert per_app
    for expr in per_app:
        assert 'app=~"$app"' in expr, expr


@then(
    "дашборд показує процесор, пам'ять, диск, мережу, стан і перезапуски апки, чергу, скачування й місце"
)
def dashboard_shows_all(world: World) -> None:
    text_ = _asset("slate-dashboard.json")
    for name in (
        "slate_app_cpu_seconds_total",
        "slate_app_memory_bytes",
        "slate_app_disk_read_bytes_total",
        "slate_app_disk_written_bytes_total",
        "slate_app_network_receive_bytes_total",
        "slate_app_network_transmit_bytes_total",
        "slate_app_up",
        "slate_dependency_up",
        "slate_app_restarts_total",
        "slate_jobs",
        "slate_jobs_oldest_due_age_seconds",
        "slate_downloads_active",
        "slate_downloads_used_bytes",
        "slate_downloads_limit_bytes",
        "slate_storage_free_bytes",
        "slate_storage_size_bytes",
    ):
        assert name in text_, name


@then(parsers.parse('є правила сповіщень "{names}"'))
def alert_rules_exist(world: World, names: str) -> None:
    found = re.findall(
        r"^\s*-?\s*alert:\s*(\S+)\s*$", _asset("slate-alerts.yml"), re.MULTILINE
    )
    assert found == [name.strip() for name in names.split(",")]


@then("у правилах нема каналу сповіщень")
def rules_have_no_channel(world: World) -> None:
    lines = _asset("slate-alerts.yml").lower().splitlines()
    text_ = "\n".join(line for line in lines if not line.lstrip().startswith("#"))
    assert "alert:" in text_
    for word in ("receiver", "contact", "telegram", "email", "slack", "webhook"):
        assert word not in text_, word


@then("правила про апки мовчать, коли апки нема")
def rules_silent_without_app(world: World) -> None:
    # Рядків про не встановлену апку нема, тож порівняння їх не дає; absent() лише для самого slate.
    for expr in _expressions():
        for inner in re.findall(r"absent\(([^)]*)\)", expr):
            assert inner.strip() == "slate_build_info", expr
    text_ = _asset("slate-alerts.yml")
    assert "AppNotRunning" in text_
    assert "slate_app_up == 0" in text_


@then("у тексті сповіщення про перезапуск є назва апки й причина")
def restart_text(world: World) -> None:
    block = _asset("slate-alerts.yml").split("alert: AppRestarted", 1)[1]
    block = re.split(r"\n\s*-?\s*alert:", block, maxsplit=1)[0]
    assert "$labels.app" in block
    assert "$labels.reason" in block
