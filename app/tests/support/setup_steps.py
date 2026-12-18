"""Спільні кроки сценаріїв майстра `slate setup` (імпортуються в тестові модулі)."""

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, then

from application.setup.wizard import SetupError
from tests.support.setup import Session


@pytest.fixture
def session(tmp_path: Path) -> Session:
    return Session(env_path=tmp_path / "etc" / "slate" / "slate.env")


@given(parsers.parse('у файлі налаштувань "{text}"'))
def env_has(session: Session, text: str) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    session.env_path.write_text(text.replace("\\n", "\n") + "\n")
    session.env_path.chmod(0o600)


@given(parsers.parse('на питання "{key}" відповідь "{answer}"'))
def answer(session: Session, key: str, answer: str) -> None:
    session.answers[key] = {"так": True, "ні": False}.get(answer, answer)


@then(parsers.parse('у виводі майстра немає "{text}"'))
def output_lacks(session: Session, text: str) -> None:
    assert not any(text in line for line in session.output)


@then(parsers.parse('у виводі майстра є "{text}"'))
def output_has(session: Session, text: str) -> None:
    assert any(text in line for line in session.output)


@then(parsers.parse('майстер зупинився з помилкою про питання "{key}"'))
def stopped_on_question(session: Session, key: str) -> None:
    assert isinstance(session.error, SetupError)
    assert key in str(session.error)
