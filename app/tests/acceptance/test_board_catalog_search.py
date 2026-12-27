"""Кроки для features/board_catalog_search.feature: пошук тайтлів у каталозі через HTTP."""

import re
import socket
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import pytest
from pydantic import AnyHttpUrl, SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from application.ports.media import TitleMatch
from application.ports.waitlist import WaitEntry
from bootstrap.api import container_of, create_app
from bootstrap.container import Container
from bootstrap.settings import Settings
from domain.identity.ids import UserId
from domain.search.releases import other_language
from domain.works.work import Work
from tests.support.clock import FakeClock
from tests.support.messenger import FakeMessenger
from tests.support.posters import FakePosters
from tests.support.search import FakeCatalog
from tests.support.torrents import FakeDownloads, FakeStreamer

scenarios("features/board_catalog_search.feature")

_USER = UserId(UUID(int=1))
_ITEM = re.compile(
    r'"(?P<name>[^"]+)" (?P<year>\d{4}) (?P<kind>фільм|серіал) з id (?P<id>\d+)'
    r'(?: і постером "(?P<poster>[^"]+)")?'
)


@dataclass
class World:
    client: TestClient
    container: Container
    catalog: FakeCatalog
    response: Any = None
    counter: int = 0
    titles: list[dict[str, Any]] = field(default_factory=list)

    def call(self, function: Any) -> Any:
        return self.client.portal.call(function)  # type: ignore[union-attr]

    def next_id(self) -> UUID:
        self.counter += 1
        return UUID(int=0xC000 + self.counter)


@pytest.fixture
def catalog() -> FakeCatalog:
    return FakeCatalog()


@pytest.fixture
def world(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    clock: FakeClock,
    catalog: FakeCatalog,
    tmp_path: Path,
) -> Iterator[World]:
    # Зовнішні сервіси — фейки: мережі в BDD нема.
    monkeypatch.setattr("bootstrap.container.build_catalog", lambda *_: catalog)
    monkeypatch.setattr(
        "bootstrap.container.TorrServer", lambda **_: FakeStreamer(clock)
    )
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: FakeDownloads()
    )
    monkeypatch.setattr("bootstrap.container.HttpPosters", lambda **_: FakePosters())
    monkeypatch.setattr("bootstrap.container.SystemClock", lambda: clock)
    monkeypatch.setattr(
        "bootstrap.container.build_messenger", lambda *_: FakeMessenger()
    )
    monkeypatch.setattr(socket, "gethostname", lambda: "slate-box")
    settings = Settings(
        environment="test",
        database_url=SecretStr(database_url),
        lan_ip="192.168.1.20",
        stream_base_url=AnyHttpUrl("http://192.168.1.20:8090"),
        strm_dir=str(tmp_path / "strm"),
        chat_channel="telegram",
        telegram_bot_token=SecretStr("123456:bot-token-for-bdd"),
        telegram_chat_id="-1001234567890",
    )
    app = create_app(settings)
    with TestClient(app, base_url="http://192.168.1.20:8000") as client:
        yield World(client, container_of(app), catalog)


def _match(item: re.Match[str]) -> TitleMatch:
    kind: Literal["movie", "tv"] = "movie" if item["kind"] == "фільм" else "tv"
    return TitleMatch(
        tmdb_id=int(item["id"]),
        kind=kind,
        title=item["name"],
        year=int(item["year"]),
        poster=item["poster"],
    )


# --- Дано ---


@given(parsers.parse('каталог на "{query}" віддає: {items}'))
def catalog_gives(world: World, query: str, items: str) -> None:
    found = [_match(item) for item in _ITEM.finditer(items)]
    assert found, "у кроці нема жодного тайтла"
    world.catalog.options[query, other_language(query)] = found


@given(
    parsers.parse(
        'каталог на "{query}" віддає {count:d} тайтлів "{name}", а останній із них точно "{exact}"'
    )
)
def catalog_gives_many(
    world: World, query: str, count: int, name: str, exact: str
) -> None:
    found = [
        TitleMatch(tmdb_id=1000 + n, kind="movie", title=f"{name} {n}", year=2000 + n)
        for n in range(1, count)
    ]
    found.append(TitleMatch(tmdb_id=1, kind="movie", title=exact, year=2021))
    world.catalog.options[query, other_language(query)] = found


@given(parsers.parse('каталог на "{query}" нічого не знає'))
def catalog_knows_nothing(world: World, query: str) -> None:
    world.catalog.options[query, other_language(query)] = []


@given("каталог недоступний")
def catalog_down(world: World) -> None:
    world.catalog.down = True


@given(parsers.parse('твір "{title}" {year:d} з id TMDB {tmdb_id:d} уже на стіні'))
def work_on_wall(world: World, title: str, year: int, tmdb_id: int) -> None:
    async def add() -> None:
        async with world.container.unit_of_work() as tx:
            await tx.works.add(
                Work(
                    id=world.next_id(),
                    kind="movie",
                    title=title,
                    year=year,
                    tmdb_id=tmdb_id,
                )
            )
            await tx.commit()

    world.call(add)


def _wait(world: World, title: str, year: int, tmdb_id: int, kind: str) -> None:
    async def add() -> None:
        async with world.container.unit_of_work() as tx:
            await tx.waitlist.add(
                WaitEntry(
                    id=world.next_id(),
                    kind="tv" if kind == "tv" else "movie",
                    tmdb_id=tmdb_id,
                    ua=title,
                    en=title,
                    year=year,
                    season=1 if kind == "tv" else None,
                    added_at=world.container.clock.now(),
                    user_id=_USER,
                )
            )
            await tx.commit()

    world.call(add)


@given(
    parsers.parse('у листі очікування є фільм "{title}" {year:d} з id TMDB {tmdb_id:d}')
)
def waiting_movie(world: World, title: str, year: int, tmdb_id: int) -> None:
    _wait(world, title, year, tmdb_id, "movie")


@given(
    parsers.parse(
        'у листі очікування є серіал "{title}" {year:d} з id TMDB {tmdb_id:d}'
    )
)
def waiting_series(world: World, title: str, year: int, tmdb_id: int) -> None:
    _wait(world, title, year, tmdb_id, "tv")


# --- Коли ---


@when(parsers.parse('шукають тайтл "{query}"'))
def search(world: World, query: str) -> None:
    world.response = world.client.get("/board/catalog", params={"query": query})


@when("шукають тайтл без запиту")
def search_without_query(world: World) -> None:
    world.response = world.client.get("/board/catalog")


# --- Тоді ---


def _items(world: World) -> list[dict[str, Any]]:
    assert world.response.status_code == 200, world.response.text
    return world.response.json()["items"]  # type: ignore[no-any-return]


def _item(world: World, tmdb_id: int) -> dict[str, Any]:
    found = [item for item in _items(world) if item["tmdb_id"] == tmdb_id]
    assert found, f"у відповіді нема тайтла {tmdb_id}: {_items(world)}"
    return found[0]


@then(parsers.parse("відповідь {status:d}"))
def status_is(world: World, status: int) -> None:
    assert world.response.status_code == status, world.response.text


@then(parsers.parse('відповідь {status:d} з кодом "{code}"'))
def error_status(world: World, status: int, code: str) -> None:
    assert world.response.status_code == status, world.response.text
    assert world.response.json()["code"] == code


@then(parsers.parse('помилка містить "{text}"'))
def error_has(world: World, text: str) -> None:
    assert text in world.response.json()["message"]


@then("у відповіді нема списку тайтлів")
def no_items(world: World) -> None:
    assert "items" not in world.response.json()


@then(parsers.parse("тайтли по порядку за id: {ids}"))
def order(world: World, ids: str) -> None:
    assert world.response.status_code == 200, world.response.text
    assert [item["tmdb_id"] for item in _items(world)] == [
        int(part) for part in ids.split(",")
    ]


@then(parsers.parse("тайтлів {count:d}"))
def count(world: World, count: int) -> None:
    assert len(_items(world)) == count


@then(parsers.parse('перший тайтл має назву "{title}"'))
def first_title(world: World, title: str) -> None:
    assert _items(world)[0]["title"] == title


@then(parsers.parse('каталог питали про "{title}" за {year:d} рік'))
def asked_with_year(world: World, title: str, year: int) -> None:
    assert (title, year) in [(t, y) for t, y, _ in world.catalog.searched]


@then("каталог не питали")
def not_asked(world: World) -> None:
    assert world.catalog.searched == []


@then(
    parsers.parse(
        'тайтл {tmdb_id:d}: тип "{kind}", назва "{title}", рік {year:d}, постер "{poster}"'
    )
)
def has_fields(
    world: World, tmdb_id: int, kind: str, title: str, year: int, poster: str
) -> None:
    item = _item(world, tmdb_id)
    assert (item["kind"], item["title"], item["year"], item["poster"]) == (
        kind,
        title,
        year,
        poster,
    )


@then(parsers.parse("тайтл {tmdb_id:d} без постера"))
def no_poster(world: World, tmdb_id: int) -> None:
    assert _item(world, tmdb_id)["poster"] is None


def _marks(world: World, tmdb_id: int) -> tuple[bool, bool]:
    item = _item(world, tmdb_id)
    return item["in_collection"], item["in_waitlist"]


@then(parsers.parse("тайтл {tmdb_id:d} у колекції і не в листі очікування"))
def in_collection(world: World, tmdb_id: int) -> None:
    assert _marks(world, tmdb_id) == (True, False)


@then(parsers.parse("тайтл {tmdb_id:d} у листі очікування і не в колекції"))
def in_waitlist(world: World, tmdb_id: int) -> None:
    assert _marks(world, tmdb_id) == (False, True)


@then(parsers.parse("тайтл {tmdb_id:d} не в колекції і не в листі очікування"))
def in_neither(world: World, tmdb_id: int) -> None:
    assert _marks(world, tmdb_id) == (False, False)
