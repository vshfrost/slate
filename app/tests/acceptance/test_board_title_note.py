"""Кроки для features/board_title_note.feature: нотатка тайтла через HTTP борди."""

import socket
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import AnyHttpUrl, SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from application.ports.played import Played
from application.ports.viewing import View
from bootstrap.api import create_app
from bootstrap.settings import Settings
from domain.identity.ids import UserId
from domain.works.work import Work
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from tests.support.clock import FakeClock
from tests.support.search import FakeCatalog
from tests.support.torrents import FakeDownloads, FakeStreamer, info_hash_of

scenarios("features/board_title_note.feature")

_USER = UserId(UUID(int=1))


@dataclass
class World:
    response: Any = None
    works: dict[str, UUID] = field(default_factory=dict)
    counter: int = 0
    # Ревізія, яку бачила кожна борда, відкривши нотатку.
    seen: dict[str, int] = field(default_factory=dict)
    opened: str = ""  # тайтл, нотатку якого відкрили двоє

    def next_id(self) -> UUID:
        self.counter += 1
        return UUID(int=0xD000 + self.counter)


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def uow(engine: Any) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, database_url: str) -> TestClient:
    monkeypatch.setattr("bootstrap.container.build_catalog", lambda *_: FakeCatalog())
    monkeypatch.setattr(
        "bootstrap.container.TorrServer", lambda **_: FakeStreamer(FakeClock())
    )
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: FakeDownloads()
    )
    monkeypatch.setattr(socket, "gethostname", lambda: "slate-box")
    settings = Settings(
        environment="test",
        database_url=SecretStr(database_url),
        lan_ip="192.168.1.20",
        chat_token=SecretStr("c" * 16),
        notificator_url=AnyHttpUrl("http://notificator.invalid"),
        notificator_token=SecretStr("n" * 16),
        chat_callback_url=AnyHttpUrl("http://notificator.invalid/chat/action"),
    )
    return TestClient(create_app(settings), base_url="http://192.168.1.20:8000")


def _at(stamp: str) -> datetime:
    return datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)


@given(
    parsers.re(
        r'роздача "(?P<link>[^"]+)" додана як "(?P<title>[^"]+)" (?P<year>\d+) "(?P<at>[^"]+)"$'
    ),
    converters={"year": int},
)
def movie_added(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    title: str,
    year: int,
    at: str,
) -> None:
    work_id = world.next_id()
    world.works[title] = work_id

    async def add() -> None:
        async with uow() as tx:
            await tx.works.add(Work(id=work_id, kind="movie", title=title, year=year))
            await tx.viewing.add_view(
                View(
                    id=world.next_id(),
                    user_id=_USER,
                    title=title,
                    quality="1080p",
                    tracker="Toloka",
                    info_hash=info_hash_of(link),
                    watched_at=_at(at),
                    work_id=work_id,
                )
            )
            await tx.commit()

    portal.call(add)


@given(parsers.parse('переглянуте без твору: фільм "{title}" {year:d}'))
def played_without_work(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str, year: int
) -> None:
    played_id = world.next_id()

    async def add() -> None:
        async with uow() as tx:
            await tx.played.add(
                Played(
                    id=played_id,
                    key=f"movie|{title}",
                    kind="movie",
                    title=title,
                    year=year,
                    season=None,
                    last_episode=None,
                    played_at=_at("2026-01-01 10:00"),
                )
            )
            await tx.commit()

    portal.call(add)


def _id_of(client: TestClient, title: str) -> str:
    wall = client.get("/board/titles").json()["items"]
    found = [item for item in wall if item["title"] == title]
    assert len(found) == 1, [item["title"] for item in wall]
    return str(found[0]["id"])


def _revision(client: TestClient, title_id: str) -> int:
    """Ревізія нотатки, яку бачить людина в картці."""
    card = client.get(f"/board/titles/{title_id}").json()
    assert "note" in card, "картка не віддає нотатку"
    return int(card["note"]["revision"])


def _put(client: TestClient, title_id: str, body: dict[str, Any]) -> Any:
    return client.put(f"/board/titles/{title_id}/note", json=body)


@when(parsers.parse('відкривають картку "{title}"'))
def open_card(client: TestClient, world: World, title: str) -> None:
    world.response = client.get(f"/board/titles/{_id_of(client, title)}")


@when(parsers.parse('читають нотатку тайтла "{title}"'))
def read_note(client: TestClient, world: World, title: str) -> None:
    world.response = client.get(f"/board/titles/{_id_of(client, title)}/note")


@when(parsers.parse('читають нотатку тайтла з id "{title_id}"'))
def read_note_by_id(client: TestClient, world: World, title_id: str) -> None:
    world.response = client.get(f"/board/titles/{title_id}/note")


@when(
    parsers.re(
        r'зберігають нотатку тайтла "(?P<title>[^"]+)" з ревізією (?P<revision>\d+): "(?P<text>[^"]*)"$'
    )
)
def save_note(
    client: TestClient, world: World, title: str, revision: str, text: str
) -> None:
    body = {"text": text, "revision": int(revision)}
    world.response = _put(client, _id_of(client, title), body)


@when(
    parsers.re(
        r'зберігають нотатку тайтла з id "(?P<title_id>[^"]+)" з ревізією (?P<revision>\d+): "(?P<text>[^"]*)"$'
    )
)
def save_note_by_id(
    client: TestClient, world: World, title_id: str, revision: str, text: str
) -> None:
    world.response = _put(client, title_id, {"text": text, "revision": int(revision)})


@when(
    parsers.parse(
        'зберігають нотатку тайтла "{title}" з ревізією {revision:d} довжиною {size:d} символ'
    )
)
def save_long(
    client: TestClient, world: World, title: str, revision: int, size: int
) -> None:
    body = {"text": "н" * size, "revision": revision}
    world.response = _put(client, _id_of(client, title), body)


@when(parsers.parse('зберігають нотатку тайтла "{title}" без ревізії: "{text}"'))
def save_without_revision(
    client: TestClient, world: World, title: str, text: str
) -> None:
    world.response = _put(client, _id_of(client, title), {"text": text})


@given(parsers.parse('нотатку тайтла "{title}" збережено: "{text}"'))
def note_stored(client: TestClient, title: str, text: str) -> None:
    title_id = _id_of(client, title)
    saved = _put(
        client, title_id, {"text": text, "revision": _revision(client, title_id)}
    )
    assert saved.status_code == 200, saved.text


@given(parsers.parse('"{first}" і "{second}" відкрили нотатку тайтла "{title}"'))
def both_opened(
    client: TestClient, world: World, first: str, second: str, title: str
) -> None:
    revision = _revision(client, _id_of(client, title))
    world.seen = {first: revision, second: revision}
    world.opened = title


@given(parsers.parse('"{who}" зберігає нотатку: "{text}"'))
@when(parsers.parse('"{who}" зберігає нотатку: "{text}"'))
def board_saves(client: TestClient, world: World, who: str, text: str) -> None:
    body = {"text": text, "revision": world.seen[who]}
    world.response = _put(client, _id_of(client, world.opened), body)


@when(parsers.parse('"{who}" перечитує нотатку й підтверджує перезапис: "{text}"'))
def overwrite_after_reread(
    client: TestClient, world: World, who: str, text: str
) -> None:
    title_id = _id_of(client, world.opened)
    fresh = client.get(f"/board/titles/{title_id}/note").json().get("revision")
    world.response = _put(client, title_id, {"text": text, "revision": fresh})


@then(parsers.parse("відповідь {status:d}"))
def status_is(world: World, status: int) -> None:
    assert world.response.status_code == status, world.response.text


@then(parsers.parse('код відмови "{code}"'))
def refusal_code(world: World, code: str) -> None:
    assert world.response.json()["code"] == code


@then(parsers.re(r'нотатка в картці: "(?P<text>[^"]*)", ревізія (?P<revision>\d+)$'))
def card_note(world: World, text: str, revision: str) -> None:
    assert world.response.status_code == 200, world.response.text
    assert world.response.json().get("note") == {
        "text": text,
        "revision": int(revision),
    }


@then(parsers.re(r'нотатка у відповіді: "(?P<text>[^"]*)", ревізія (?P<revision>\d+)$'))
def response_note(world: World, text: str, revision: str) -> None:
    assert world.response.status_code == 200, world.response.text
    body = world.response.json()
    assert (body.get("text"), body.get("revision")) == (text, int(revision))
