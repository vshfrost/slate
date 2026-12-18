"""Кроки для features/setup_firewall.feature."""

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.ports.setup import FirewallRule
from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from tests.support.setup import FakeNetwork, FakeUfw, Session
from tests.support.setup_steps import (
    answer,
    env_has,
    output_has,
    output_lacks,
    session,
    stopped_on_question,
)

__all__ = [
    "answer",
    "env_has",
    "output_has",
    "output_lacks",
    "session",
    "stopped_on_question",
]

scenarios("features/setup_firewall.feature")


@pytest.fixture
def ufw() -> FakeUfw:
    return FakeUfw()


def _run(session: Session, ufw: FakeUfw) -> None:
    steps = build_steps(FakeNetwork([]), LocalFolders(), UfwFirewall(ufw))
    try:
        Setup(steps, session.prompter(), session.settings).run("firewall")
    except SetupError as error:
        session.error = error


@given(
    parsers.parse(
        'у файлі налаштувань мережу "{cidr}" і порти Jellyfin {jellyfin:d}, TorrServer {torrserver:d}'
    )
)
def env_network(session: Session, cidr: str, jellyfin: int, torrserver: int) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    session.env_path.write_text(
        f"SLATE_LAN_CIDR={cidr}\nSLATE_JELLYFIN_PORT={jellyfin}\n"
        f"SLATE_TORRSERVER_PORT={torrserver}\n"
    )
    session.env_path.chmod(0o600)


@given("порожній файл налаштувань")
def env_empty(session: Session) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    session.env_path.write_text("")
    session.env_path.chmod(0o600)


@given("ufw без правил")
def ufw_empty(ufw: FakeUfw) -> None:
    assert ufw.rules == []


@given(parsers.parse('ufw уже дозволяє порт {port:d} з "{source}"'))
def ufw_has(ufw: FakeUfw, port: int, source: str) -> None:
    ufw.rules.append(FirewallRule(source, port))


@when('запускають крок "firewall" майстра slate')
def run_firewall(session: Session, ufw: FakeUfw) -> None:
    _run(session, ufw)


@when('запускають крок "firewall" майстра slate ще раз з тими самими відповідями')
def run_firewall_again(session: Session, ufw: FakeUfw) -> None:
    session.answers.clear()
    session.answers["firewall:apply"] = True
    _run(session, ufw)


@then(parsers.parse('ufw дозволяє порт {port:d} з "{source}"'))
def ufw_allows(session: Session, ufw: FakeUfw, port: int, source: str) -> None:
    assert session.error is None
    assert FirewallRule(source, port) in ufw.rules


@then("ufw не дозволяє нічого, крім цих двох правил")
def ufw_only_two(ufw: FakeUfw) -> None:
    assert len(ufw.rules) == 2


@then(parsers.parse("ufw має рівно {count:d} прав{_ending}"))
def ufw_count(ufw: FakeUfw, count: int, _ending: str) -> None:
    assert len(ufw.rules) == count


@then(parsers.parse('майстер зупинився з порадою пройти крок "{name}"'))
def advise_step(session: Session, name: str) -> None:
    assert isinstance(session.error, SetupError)
    assert f"slate setup {name}" in str(session.error)
