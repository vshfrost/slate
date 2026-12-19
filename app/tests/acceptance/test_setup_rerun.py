"""Кроки для features/setup_rerun.feature."""

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.support.setup import Session
from tests.support.setup_full import FullPass

scenarios("features/setup_rerun.feature")


@pytest.fixture
def full(tmp_path: Path) -> FullPass:
    return FullPass(tmp_path)


@given(parsers.parse("генератор паролів видає {values}"))
def passwords(full: FullPass, values: str) -> None:
    full.passwords = [item.strip().strip('"') for item in values.split(",")]


@given(parsers.parse("TorrServer працює на порту {port:d}"))
def torrserver_port(full: FullPass, port: int) -> None:
    full.torrserver.port = port


@given("майстер уже пройшов загальний прохід")
def passed_once(session: Session, full: FullPass) -> None:
    full.run(session)
    assert session.error is None, session.error
    session.asked.clear()
    session.output.clear()


@when("запускають майстер на чистому сервері")
def run_clean(session: Session, full: FullPass) -> None:
    full.run(session)


@when("запускають майстер удруге")
def run_again(session: Session, full: FullPass) -> None:
    session.asked.clear()
    session.output.clear()
    full.run(session)


@when(parsers.parse('запускають крок "{name}" майстра'))
def run_step(session: Session, full: FullPass, name: str) -> None:
    full.run(session, name)


@then("майстер удруге нічого не питав")
def asked_nothing(session: Session) -> None:
    assert session.error is None, session.error
    assert session.asked == []


@then(parsers.parse('майстер питав лише "{key}"'))
def asked_only_key(session: Session, key: str) -> None:
    assert session.error is None, session.error
    assert session.asked == [key]


@then(parsers.parse('майстер питав "{key}"'))
def asked(session: Session, key: str) -> None:
    assert key in session.asked, (session.asked, session.error)


@then(parsers.parse('майстер не питав "{key}"'))
def not_asked(session: Session, key: str) -> None:
    assert session.error is None, session.error
    assert key not in session.asked
