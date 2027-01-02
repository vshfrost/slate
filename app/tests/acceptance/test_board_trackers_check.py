"""Кроки для features/board_trackers_check.feature: перевірка одного трекера через HTTP.

Prowlarr — фейковий API (`FakeProwlarrApi`) під справжнім клієнтом `ProwlarrIndex`: тіло перевірки, ліміт і повтори видно так,
як їх бачить Prowlarr.
"""

import copy
import logging
import threading
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.testclient import TestClient

from bootstrap.api import create_app
from bootstrap.settings import Settings
from infrastructure.db.schema import metadata
from tests.support.messenger import FakeMessenger
from tests.support.prowlarr import FakeProwlarrApi
from tests.support.torrents import FakeDownloads

scenarios("features/board_trackers_check.feature")

KEY = "PROWLARR-API-KEY-FOR-TESTS"
WAIT = 10


@dataclass
class World:
    client: TestClient
    prowlarr: FakeProwlarrApi
    response: Any = None
    first: dict[str, Any] = field(default_factory=dict)
    started: threading.Event = field(default_factory=threading.Event)
    release: threading.Event = field(default_factory=threading.Event)

    def body(self) -> dict[str, Any]:
        assert self.response is not None, "перевірки ще не було"
        body: dict[str, Any] = self.response.json()
        return body


@pytest.fixture
def prowlarr() -> FakeProwlarrApi:
    return FakeProwlarrApi(KEY)


@pytest.fixture
def world(
    monkeypatch: pytest.MonkeyPatch, database_url: str, prowlarr: FakeProwlarrApi
) -> Iterator[World]:
    monkeypatch.setattr(urllib.request, "urlopen", prowlarr.urlopen)
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: FakeDownloads()
    )
    monkeypatch.setattr(
        "bootstrap.container.build_messenger", lambda *_: FakeMessenger()
    )
    settings = Settings(
        environment="test",
        database_url=SecretStr(database_url),
        lan_ip="192.168.1.20",
        prowlarr_api_key=SecretStr(KEY),
    )
    with TestClient(
        create_app(settings), base_url="http://192.168.1.20:8000"
    ) as client:
        yield World(client, prowlarr)


def _indexer(indexer_id: int, name: str) -> dict[str, Any]:
    return {
        "id": indexer_id,
        "name": name,
        "privacy": "private",
        "enable": True,
        "implementation": "Cardigann",
        "fields": [
            {"name": "username", "value": "olesia"},
            {"name": "password", "value": "********"},
        ],
        "tags": [],
    }


def _one(world: World, indexer_id: int) -> dict[str, Any]:
    return next(i for i in world.prowlarr.indexers if i["id"] == indexer_id)


def _check(world: World, indexer_id: int) -> Any:
    return world.client.post(f"/board/trackers/{indexer_id}/test")


# --- Дано ---


@given(parsers.parse("Prowlarr має трекери {listed}"))
def indexers_known(world: World, listed: str) -> None:
    for chunk in listed.split(","):
        name, _, number = chunk.strip().partition(" (")
        world.prowlarr.indexers.append(
            _indexer(int(number.rstrip(")")), name.strip('"'))
        )


@given(parsers.parse('Prowlarr відмовляє трекеру {indexer_id:d} текстом "{message}"'))
def refusal(world: World, indexer_id: int, message: str) -> None:
    world.prowlarr.test_failures[indexer_id] = message


@given(parsers.parse("Prowlarr не встигає перевірити трекер {indexer_id:d}"))
def too_slow(world: World, indexer_id: int) -> None:
    world.prowlarr.slow.add(indexer_id)


@given(parsers.parse("трекер {indexer_id:d} вимкнений у Prowlarr"))
def disabled_in_prowlarr(world: World, indexer_id: int) -> None:
    _one(world, indexer_id)["enable"] = False


@given(parsers.parse('у трекері {indexer_id:d} відкритий пароль "{password}"'))
def open_password(world: World, indexer_id: int, password: str) -> None:
    for item in _one(world, indexer_id)["fields"]:
        if item["name"] == "password":
            item["value"] = password


@given("Prowlarr не відповідає")
def prowlarr_down(world: World) -> None:
    world.prowlarr.down = True


@given(parsers.parse("перша перевірка трекера {indexer_id:d} ще йде"))
def first_is_running(world: World, indexer_id: int) -> None:
    def hold() -> None:
        world.started.set()
        assert world.release.wait(WAIT), "перша перевірка не дочекалась кінця"

    world.prowlarr.checking = hold

    def run() -> None:
        try:
            world.first["response"] = _check(world, indexer_id)
        except Exception as error:
            world.first["error"] = error

    thread = threading.Thread(target=run)
    thread.start()
    world.first["thread"] = thread
    assert world.started.wait(WAIT), "перша перевірка не дійшла до Prowlarr"
    world.prowlarr.checking = None


# --- Коли ---


@when(parsers.parse('"{who}" перевіряє трекер {indexer_id:d}'))
def check(world: World, who: str, indexer_id: int) -> None:
    world.response = _check(world, indexer_id)


@when("перша перевірка закінчується")
def first_finishes(world: World) -> None:
    world.release.set()
    world.first["thread"].join(WAIT)
    assert not world.first["thread"].is_alive()


# --- Тоді ---


@then(parsers.parse("відповідь {status:d}"))
def status_is(world: World, status: int) -> None:
    assert world.response.status_code == status, world.response.text


@then(parsers.parse('код відмови "{code}"'))
def error_code(world: World, code: str) -> None:
    assert world.body()["code"] == code


@then(parsers.parse('статус перевірки "{status}"'))
def check_status(world: World, status: str) -> None:
    assert world.response.status_code == 200, world.response.text
    assert world.body()["status"] == status


@then(parsers.parse('перша перевірка відповіла "{status}"'))
def first_status(world: World, status: str) -> None:
    assert world.first["response"].status_code == 200, world.first["response"].text
    assert world.first["response"].json()["status"] == status


@then("пояснення не порожнє")
def reason_is_given(world: World) -> None:
    assert world.body()["reason"].strip()


@then(parsers.parse('пояснення не порожнє і не містить "{fragment}"'))
def reason_is_plain(world: World, fragment: str) -> None:
    assert world.body()["reason"].strip()
    assert fragment not in world.body()["reason"]


@then("перевірку обмежено 30 секундами")
def limited_to_30_seconds(world: World) -> None:
    assert world.prowlarr.timeouts[("POST", "indexer/test")] == [30]


@then("Prowlarr не отримав жодної перевірки")
def no_check_received(world: World) -> None:
    assert world.prowlarr.tested == []


@then("Prowlarr отримав рівно одну перевірку")
def one_check_received(world: World) -> None:
    assert len(world.prowlarr.tested) == 1


@then(
    parsers.parse(
        "Prowlarr отримав на перевірку те саме тіло трекера {indexer_id:d}, що віддав"
    )
)
def same_body(world: World, indexer_id: int) -> None:
    assert world.prowlarr.tested == [copy.deepcopy(_one(world, indexer_id))]


def _database_text(world: World, portal: BlockingPortal, engine: AsyncEngine) -> str:
    async def dump() -> str:
        rows: list[str] = []
        async with engine.connect() as connection:
            for table in metadata.sorted_tables:
                result = await connection.execute(
                    text(f'SELECT t::text FROM "{table.name}" t')  # noqa: S608
                )
                rows += [row[0] for row in result]
        return "\n".join(rows)

    return portal.call(dump)


@then(parsers.parse('пароль "{password}" не потрапив у відповідь, базу й журнал'))
def password_nowhere(
    world: World,
    password: str,
    portal: BlockingPortal,
    engine: AsyncEngine,
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert world.response is not None
    assert world.prowlarr.tested, "перевірки не було"
    assert password in str(world.prowlarr.tested), "пароля в тілі перевірки нема"
    assert password not in world.response.text
    assert password not in _database_text(world, portal, engine)
    assert password not in _app_log(caplog)


@then(parsers.parse('у відповіді й журналі нема "{fragment}"'))
def fragment_nowhere(
    world: World, fragment: str, caplog: pytest.LogCaptureFixture
) -> None:
    assert fragment not in world.response.text
    assert fragment not in _app_log(caplog)


def _app_log(caplog: pytest.LogCaptureFixture) -> str:
    """Журнал застосунку; записи самого pytest-bdd несуть тексти кроків сценарію, а не роботу сервера."""
    return "\n".join(
        record.getMessage()
        for record in caplog.records
        if not record.name.startswith("pytest_bdd")
    )


@pytest.fixture(autouse=True)
def _log_everything(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
