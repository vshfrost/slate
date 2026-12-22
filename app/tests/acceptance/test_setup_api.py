"""Кроки для features/setup_api.feature."""

import socket
from collections.abc import Iterator
from contextlib import closing

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.ports.setup import FirewallRule
from application.setup.address import RefreshAddress
from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.jellyfin_refresh import JellyfinLibraryRefresh
from infrastructure.setup.network import IpNetwork
from infrastructure.setup.ports import LocalPorts
from infrastructure.setup.strm import LocalStrmFiles
from tests.support.setup import (
    FakeIp,
    FakeNetwork,
    FakePorts,
    FakeServices,
    FakeUfw,
    Session,
)
from tests.support.setup_jellyfin import FakeJellyfinServer

scenarios("features/setup_api.feature")


@pytest.fixture
def ufw() -> FakeUfw:
    return FakeUfw()


@pytest.fixture
def ports() -> FakePorts:
    return FakePorts()


@pytest.fixture
def now() -> FakeIp:
    return FakeIp()


@pytest.fixture
def services() -> FakeServices:
    return FakeServices()


def _run(session: Session, ufw: FakeUfw, ports: FakePorts) -> None:
    steps = build_steps(FakeNetwork([]), LocalFolders(), UfwFirewall(ufw), ports=ports)
    try:
        Setup(steps, session.prompter(), session.settings).run("api")
    except SetupError as error:
        session.error = error


@given(parsers.parse('у файлі налаштувань "{text}"'))
def env_has(session: Session, text: str) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    session.env_path.write_text(text.replace("\\n", "\n") + "\n")
    session.env_path.chmod(0o600)


@given("порожній файл налаштувань")
def env_empty(session: Session) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    session.env_path.write_text("")
    session.env_path.chmod(0o600)


@given("ufw без правил")
def ufw_empty(ufw: FakeUfw) -> None:
    assert ufw.rules == []


@given(parsers.parse("порт {port:d} слухає іще якась програма"))
def port_busy(ports: FakePorts, port: int) -> None:
    ports.busy.add(port)


@given(parsers.parse('сервер тепер має адресу "{spec}"'))
def now_address(now: FakeIp, spec: str) -> None:
    now.interfaces = [("eth0", spec, False)]
    now.default_routes = [("eth0", 100)]


@when('запускають крок "api" майстра slate')
def run_api(session: Session, ufw: FakeUfw, ports: FakePorts) -> None:
    _run(session, ufw, ports)


@when('запускають крок "api" майстра slate ще раз')
def run_api_again(session: Session, ufw: FakeUfw, ports: FakePorts) -> None:
    session.output.clear()
    _run(session, ufw, ports)


@when("slate перевіряє адресу сервера")
def check_address(
    session: Session, now: FakeIp, services: FakeServices, ufw: FakeUfw
) -> None:
    RefreshAddress(
        IpNetwork(now),
        session.settings,
        LocalStrmFiles(),
        UfwFirewall(ufw),
        services,
        JellyfinLibraryRefresh(urlopen=FakeJellyfinServer().urlopen),
        session.output.append,
    ).execute()


@then(parsers.parse('у файлі налаштувань "{key}" = "{value}"'))
def env_value(session: Session, key: str, value: str) -> None:
    assert session.error is None
    assert session.settings.read().get(key) == value


@then(parsers.parse('у файлі налаштувань нема "{key}"'))
def env_missing(session: Session, key: str) -> None:
    assert key not in session.settings.read()


@then(parsers.parse('ufw дозволяє порт {port:d} з "{source}"'))
def ufw_allows(session: Session, ufw: FakeUfw, port: int, source: str) -> None:
    assert session.error is None
    assert FirewallRule(source, port) in ufw.rules


@then(parsers.re(r"ufw має рівно (?P<count>\d+) прав\w+"))
def ufw_count(ufw: FakeUfw, count: str) -> None:
    assert len(ufw.rules) == int(count)


@then(parsers.parse('у виводі майстра є "{text}"'))
def output_has(session: Session, text: str) -> None:
    assert text in "\n".join(session.output)


@then("майстер не скаржиться на зайнятий порт")
def no_busy_complaint(session: Session) -> None:
    assert "зайнятий" not in "\n".join(session.output)


@then(parsers.parse('майстер зупинився з порадою пройти крок "{name}"'))
def advise_step(session: Session, name: str) -> None:
    assert isinstance(session.error, SetupError)
    assert f"slate setup {name}" in str(session.error)


@then("служби slate перезапущено один раз")
def restarted_once(services: FakeServices) -> None:
    assert services.restarts == 1


@pytest.fixture
def real_port() -> int:
    with closing(socket.socket()) as probe:
        probe.bind(("0.0.0.0", 0))  # noqa: S104 — перевірка порту на всіх адресах
        port = int(probe.getsockname()[1])
    return port


@pytest.fixture
def listeners() -> Iterator[list[socket.socket]]:
    held: list[socket.socket] = []
    yield held
    for sock in held:
        sock.close()


@given("вільний порт на цьому комп'ютері")
def free_port(real_port: int) -> None:
    assert real_port > 0


@when("на цьому порту починає слухати програма")
def start_listening(real_port: int, listeners: list[socket.socket]) -> None:
    sock = socket.socket()
    sock.bind(("0.0.0.0", real_port))  # noqa: S104 — як справжня служба
    sock.listen()
    listeners.append(sock)


@then("перевірка порту каже, що він вільний")
def probe_free(real_port: int) -> None:
    assert not LocalPorts().is_busy(real_port)


@then("перевірка порту каже, що він зайнятий")
def probe_busy(real_port: int) -> None:
    assert LocalPorts().is_busy(real_port)
