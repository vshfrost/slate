"""Кроки для features/setup_torrserver.feature."""

import urllib.request
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when

from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from bootstrap.settings import Settings
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.torrserver import TorrServerWebApi
from infrastructure.torrents.torrserver import TorrServer
from tests.support.setup import FakeNetwork, FakeUfw, Session
from tests.support.setup_torrents import FakeTorrServer

scenarios("features/setup_torrserver.feature")


@pytest.fixture
def torrserver() -> FakeTorrServer:
    return FakeTorrServer()


def _run(session: Session, torrserver: FakeTorrServer) -> None:
    api = TorrServerWebApi(
        urlopen=torrserver.urlopen, attempts=2, pause=0, sleep=lambda _: None
    )
    steps = build_steps(
        FakeNetwork([]), LocalFolders(), UfwFirewall(FakeUfw()), torrserver=api
    )
    try:
        Setup(steps, session.prompter(), session.settings).run("torrserver")
    except SetupError as error:
        session.error = error


@given("TorrServer працює зі стандартними налаштуваннями")
def torrserver_default(torrserver: FakeTorrServer) -> None:
    assert torrserver.settings["CacheSize"] == 64 * 1024 * 1024


@given(parsers.parse("TorrServer працює на порту {port:d}"))
def torrserver_port(torrserver: FakeTorrServer, port: int) -> None:
    torrserver.port = port


@given(parsers.parse("TorrServer не відповідає на перші {count:d} запитів"))
@given(parsers.parse("TorrServer не відповідає на перші {count:d} запити"))
def torrserver_down(torrserver: FakeTorrServer, count: int) -> None:
    torrserver.down_for = count


@given("TorrServer відхиляє запис налаштувань")
def torrserver_rejects(torrserver: FakeTorrServer) -> None:
    torrserver.rejects_set = True


@given(parsers.parse('на питання "{key}" відповідь повтор один раз'))
def answer_retry_once(session: Session, key: str) -> None:
    session.answers[key] = ["так"]


@given(parsers.parse('у TorrServer є торент "{name}"'))
def torrserver_has_torrent(torrserver: FakeTorrServer, name: str) -> None:
    torrserver.torrents.append(name)


@given(parsers.parse('крок "torrserver" уже пройдено'))
def torrserver_done(session: Session, torrserver: FakeTorrServer) -> None:
    _run(session, torrserver)
    assert session.error is None, session.error


@given(
    parsers.parse(
        'у TorrServer людина ввімкнула "{flag}" і задала "{path_key}" "{path}"'
    )
)
def person_tuned(
    torrserver: FakeTorrServer, flag: str, path_key: str, path: str
) -> None:
    torrserver.settings[flag] = True
    torrserver.settings[path_key] = path


@when('запускають крок "torrserver"')
@when('запускають крок "torrserver" ще раз')
def run_torrserver(session: Session, torrserver: FakeTorrServer) -> None:
    _run(session, torrserver)


@then(parsers.parse("TorrServer отримав розмір кешу {size:d} байт"))
def cache_size_applied(session: Session, torrserver: FakeTorrServer, size: int) -> None:
    assert session.error is None, session.error
    assert torrserver.settings["CacheSize"] == size


@then(parsers.parse('TorrServer зберіг "{key}" зі значенням {value}'))
def setting_kept(torrserver: FakeTorrServer, key: str, value: str) -> None:
    expected: Any = {"true": True, "false": False}.get(value)
    if expected is None:
        expected = int(value) if value.isdecimal() else value.strip('"')
    assert torrserver.settings[key] == expected


@then("TorrServer отримав запит списку торентів")
def list_requested(session: Session, torrserver: FakeTorrServer) -> None:
    assert session.error is None, session.error
    assert "POST /torrents" in torrserver.requests


@then(
    parsers.parse(
        'налаштування slate читають TorrServer за записаною адресою і бачать торент "{name}"'
    )
)
def slate_sees_torrserver(
    session: Session,
    torrserver: FakeTorrServer,
    portal: BlockingPortal,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    for key, value in session.settings.read().items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("SLATE_DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("SLATE_CHAT_CHANNEL", "telegram")
    monkeypatch.setenv("SLATE_TELEGRAM_BOT_TOKEN", "1:token")
    monkeypatch.setenv("SLATE_TELEGRAM_CHAT_ID", "-1")
    monkeypatch.setattr(urllib.request, "urlopen", torrserver.urlopen)
    settings = Settings()
    client = TorrServer(
        base_url=str(settings.torrserver_url),
        prowlarr_url="http://127.0.0.1:9696",
        api_key="",
    )
    assert name in portal.call(client.listed).values()


@then("майстер зупинився з поясненням, що TorrServer не відповідає")
def stopped_unavailable(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "TorrServer" in str(session.error)
    assert "не відповідає" in str(session.error)


@then("майстер зупинився з поясненням, що TorrServer відхилив налаштування")
def stopped_rejected(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "TorrServer" in str(session.error)
    assert "відхилив" in str(session.error)


@then(parsers.parse('у TorrServer досі є торент "{name}"'))
def torrent_still_there(
    session: Session, torrserver: FakeTorrServer, name: str
) -> None:
    assert session.error is None, session.error
    assert name in torrserver.torrents
