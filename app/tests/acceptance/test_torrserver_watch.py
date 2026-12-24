"""Кроки для features/torrserver_watch.feature."""

from datetime import timedelta

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.torrserver_watch import WatchTorrServer
from tests.support.clock import FakeClock
from tests.support.torrserver_watch import (
    FakeTorrServer,
    FakeWatchRecord,
    FakeWatchState,
)

scenarios("features/torrserver_watch.feature")

_TICK = timedelta(minutes=1)


@pytest.fixture
def server() -> FakeTorrServer:
    return FakeTorrServer()


@pytest.fixture
def journal() -> list[str]:
    return []


@pytest.fixture
def record() -> FakeWatchRecord:
    return FakeWatchRecord()


@pytest.fixture
def watch(
    server: FakeTorrServer,
    clock: FakeClock,
    journal: list[str],
    record: FakeWatchRecord,
) -> WatchTorrServer:
    return WatchTorrServer(
        server, server, FakeWatchState(), clock, journal.append, record
    )


def _tick(watch: WatchTorrServer, server: FakeTorrServer) -> None:
    server.checks_in_tick = 0
    watch.execute()


@given("TorrServer працює і простоює")
def running_idle(watch: WatchTorrServer, server: FakeTorrServer) -> None:
    _tick(watch, server)


@given("TorrServer не віддає список роздач")
@when("TorrServer не віддає список роздач")
def list_down(server: FakeTorrServer) -> None:
    server.list_down = True


@when("TorrServer знову віддає список роздач")
def list_up(server: FakeTorrServer) -> None:
    server.list_down = False


@given("TorrServer зупинено вручну")
@when("TorrServer зупинено вручну")
def stopped(server: FakeTorrServer) -> None:
    server.running = False


@when("TorrServer запущено вручну")
def started(server: FakeTorrServer) -> None:
    server.running = True
    server.pid += 1
    server.cpu_seconds = 0.0


@given("роздача стане активною, коли перед перезапуском список спитають ще раз")
def joins_on_recheck(server: FakeTorrServer) -> None:
    server.joins_on_recheck = True


@when(
    parsers.parse(
        "{minutes:d} хв поспіль TorrServer бере {cores:g} ядра, активних роздач {active:d}"
    )
)
def minutes_pass(
    watch: WatchTorrServer,
    server: FakeTorrServer,
    clock: FakeClock,
    minutes: int,
    cores: float,
    active: int,
) -> None:
    server.active = active
    for _ in range(minutes):
        clock.advance(_TICK)
        server.cpu_seconds += cores * _TICK.total_seconds()
        _tick(watch, server)


@then("torrserver.service не перезапущено")
def not_restarted(server: FakeTorrServer) -> None:
    assert server.restarts == 0


@then(parsers.parse("torrserver.service перезапущено {count:d} раз"))
@then(parsers.parse("torrserver.service перезапущено {count:d} рази"))
def restarted(server: FakeTorrServer, count: int) -> None:
    assert server.restarts == count


@then("torrserver.service не запущено")
def not_started(server: FakeTorrServer) -> None:
    assert server.starts == 0


@then(
    parsers.parse(
        'в журналі є причина, навантаження "{load}" і тривалість "{duration}"'
    )
)
def journal_explains(journal: list[str], load: str, duration: str) -> None:
    assert len(journal) == 1
    line = journal[0]
    assert "завис" in line
    assert "torrserver.service" in line
    assert load in line
    assert duration in line


@then("в журналі нічого немає")
def journal_empty(journal: list[str]) -> None:
    assert journal == []


@then(parsers.parse('у списку TorrServer лишилася збережена роздача "{info_hash}"'))
def saved_kept(server: FakeTorrServer, info_hash: str) -> None:
    assert info_hash in server.saved


@then(parsers.parse("записано {count:d} зависання"))
@then(parsers.parse("записано {count:d} зависань"))
def hangs_recorded(record: FakeWatchRecord, count: int) -> None:
    assert len(record.hangs) == count


@then("час останнього зависання — зараз")
def hang_time_is_now(record: FakeWatchRecord, clock: FakeClock) -> None:
    assert record.hangs[-1] == clock.now()


@when("перевірка спрацьовує")
def check_runs(watch: WatchTorrServer, server: FakeTorrServer) -> None:
    _tick(watch, server)


@then("час останньої перевірки — зараз")
def run_time_is_now(record: FakeWatchRecord, clock: FakeClock) -> None:
    assert record.runs
    assert record.runs[-1] == clock.now()
