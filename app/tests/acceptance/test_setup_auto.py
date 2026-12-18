"""Кроки для features/setup_auto.feature."""

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.ports.setup import FirewallRule
from tests.support.setup import Session
from tests.support.setup_full import FullPass

scenarios("features/setup_auto.feature")


@pytest.fixture
def full(tmp_path: Path) -> FullPass:
    return FullPass(tmp_path)


@given(parsers.parse('сервер має інтерфейс "{name}" з адресою "{spec}"'))
def has_interface(full: FullPass, name: str, spec: str) -> None:
    # Перед eth0: «перша адреса списку» тут не та, що потрібна.
    full.ip.interfaces.insert(0, (name, spec, False))


@given(parsers.parse('типовий маршрут іде через "{name}" з метрикою {metric:d}'))
def default_route_metric(full: FullPass, name: str, metric: int) -> None:
    full.ip.default_routes.insert(0, (name, metric))


@given("сервер без типового маршруту")
def no_default_route(full: FullPass) -> None:
    full.ip.default_routes = []


@given("ufw вимкнений")
def ufw_off(full: FullPass) -> None:
    full.ufw.active = False


@given(parsers.parse('система має часову зону "{zone}"'))
def system_zone(full: FullPass, zone: str) -> None:
    full.system.zone = zone


@given("система не знає часової зони")
def system_no_zone(full: FullPass) -> None:
    full.system.zone = None


@given(parsers.parse("на диску вільно {gigabytes:d} ГБ"))
def free_space(full: FullPass, gigabytes: int) -> None:
    full.system.free = float(gigabytes)


@when("запускають майстер на чистому сервері")
def run_clean(session: Session, full: FullPass) -> None:
    full.run(session)


@then(parsers.parse('майстер питав лише "{key}"'))
def asked_only(session: Session, key: str) -> None:
    assert session.error is None, session.error
    assert session.asked == [key]


@then(parsers.parse('майстер зупинився з порадою "{text}"'))
def stopped_with_advice(session: Session, text: str) -> None:
    assert session.error is not None
    assert text in str(session.error)


@then("майстер нічого не записав у файл налаштувань")
def nothing_written(session: Session) -> None:
    assert not session.env_path.exists() or session.settings.read() == {}


@then("TorrServer і qBittorrent відповіли майстру")
def services_answered(full: FullPass) -> None:
    assert "POST /torrents" in full.torrserver.requests
    assert full.qbit.running


@then("теки медіа, скачувань і .strm створено")
def folders_made(full: FullPass) -> None:
    assert set(full.folders.made) == {
        "/srv/media",
        "/srv/media/downloads",
        "/srv/media/strm",
    }


@then(parsers.parse('ufw дозволив порти 8096 і 8090 для "{cidr}"'))
def ufw_allowed(session: Session, full: FullPass, cidr: str) -> None:
    assert session.error is None, session.error
    assert FirewallRule(cidr, 8096) in full.ufw.rules
    assert FirewallRule(cidr, 8090) in full.ufw.rules


@then("ufw не вмикали")
def ufw_not_enabled(full: FullPass) -> None:
    assert not any(command[:1] == ["enable"] for command in full.ufw.commands)
    assert full.ufw.active is False
