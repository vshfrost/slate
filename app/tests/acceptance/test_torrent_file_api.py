"""Кроки для features/torrent_file_api.feature."""

import socket
from collections.abc import Iterator
from typing import Any

import pytest
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from application.identity.provision import ProvisionEntry, ProvisionUsers
from bootstrap.api import create_app
from bootstrap.settings import Settings
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from infrastructure.db.unit_of_work import unit_of_work_factory
from tests.support.clock import FakeClock
from tests.support.search import FakeCatalog
from tests.support.torrent_file import TRACKER, torrent_file
from tests.support.torrents import FakeDownloads, FakeStreamer

scenarios("features/torrent_file_api.feature")


class Reply:
    response: Any = None
    id: str = ""


@pytest.fixture
def reply() -> Reply:
    return Reply()


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch, database_url: str, clock: FakeClock
) -> Iterator[TestClient]:
    # Зовнішні сервіси — фейки: мережі в BDD нема.
    streamer, downloads = FakeStreamer(clock), FakeDownloads()
    monkeypatch.setattr("bootstrap.container.build_catalog", lambda *_: FakeCatalog())
    monkeypatch.setattr("bootstrap.container.TorrServer", lambda **_: streamer)
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: downloads
    )
    monkeypatch.setattr(socket, "gethostname", lambda: "slate-box")
    settings = Settings(
        environment="test",
        database_url=SecretStr(database_url),
        lan_ip="192.168.1.20",
    )
    # `with` запускає lifespan, який закриває пул з'єднань застосунку.
    with TestClient(
        create_app(settings), base_url="http://192.168.1.20:8000"
    ) as client:
        yield client


@given(parsers.parse('в базі є людина чату "{chat_user_id}"'))
def person(portal: Any, engine: Any, ids: Any, chat_user_id: str) -> None:
    portal.call(
        ProvisionUsers(uow=unit_of_work_factory(engine), ids=ids).execute,
        [ProvisionEntry(ChatUserId(chat_user_id), Role.USER)],
    )


@when(parsers.parse('на POST "{path}" надсилають файл .torrent "{name}"'))
def post_file(client: TestClient, reply: Reply, path: str, name: str) -> None:
    content = torrent_file(name, [(f"{name}.mkv", 10 * 1024**2)])
    reply.response = client.post(path, content=content)
    if reply.response.status_code == 201:
        reply.id = reply.response.json()["id"]


@when(parsers.parse('на POST "{path}" надсилають текст "{text}"'))
def post_text(client: TestClient, reply: Reply, path: str, text: str) -> None:
    reply.response = client.post(path, content=text.encode())


@then(parsers.parse('відповідь 201 з назвою "{name}" і одним файлом'))
def created(reply: Reply, name: str) -> None:
    assert reply.response.status_code == 201, reply.response.text
    body = reply.response.json()
    assert body["name"] == name
    assert len(body["files"]) == 1


@then("у відповіді нема адрес трекерів")
def no_trackers(reply: Reply) -> None:
    assert "tracker.example" not in reply.response.text
    assert TRACKER not in reply.response.text


@then(parsers.parse('відповідь має поля "{first}", "{second}" і "{third}"'))
def has_fields(reply: Reply, first: str, second: str, third: str) -> None:
    body = reply.response.json()
    assert (body[first], body[second], body[third]) == (None, None, False)


@then(parsers.parse('стан файлу за GET дає етап "{stage}"'))
def state(client: TestClient, reply: Reply, stage: str) -> None:
    assert client.get(f"/torrent-files/{reply.id}").json()["stage"] == stage


@then(parsers.parse('відповідь 422 з текстом "{text}"'))
def refused(reply: Reply, text: str) -> None:
    assert reply.response.status_code == 422
    assert reply.response.json()["message"] == text
