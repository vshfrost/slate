"""Кроки для features/setup_tmdb.feature."""

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.tmdb import TmdbKeyCheck
from tests.support.setup import FakeNetwork, FakeUfw, Session
from tests.support.setup_services import FakeTmdbApi

scenarios("features/setup_tmdb.feature")


@pytest.fixture
def tmdb() -> FakeTmdbApi:
    return FakeTmdbApi(set())


@given(parsers.parse('TMDB приймає ключ "{key}"'))
def tmdb_accepts(tmdb: FakeTmdbApi, key: str) -> None:
    tmdb.valid.add(key)


@given("TMDB недоступний")
def tmdb_down(tmdb: FakeTmdbApi) -> None:
    tmdb.down = True


@when('запускають крок "tmdb"')
def run_tmdb(session: Session, tmdb: FakeTmdbApi) -> None:
    steps = build_steps(
        FakeNetwork([]),
        LocalFolders(),
        UfwFirewall(FakeUfw()),
        tmdb=TmdbKeyCheck(urlopen=tmdb.urlopen),
    )
    try:
        Setup(steps, session.prompter(), session.settings).run("tmdb")
    except SetupError as error:
        session.error = error


@then(parsers.parse('TMDB отримав запити з ключами "{keys}"'))
def tmdb_requested(session: Session, tmdb: FakeTmdbApi, keys: str) -> None:
    assert session.error is None, session.error
    assert tmdb.requested == keys.split(", ")


@then("TMDB не отримував запитів")
def tmdb_silent(tmdb: FakeTmdbApi) -> None:
    assert tmdb.requested == []


@then("майстер зупинився з поясненням, що TMDB недоступний")
def stopped_unavailable(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "TMDB" in str(session.error)
    assert "недоступний" in str(session.error)
