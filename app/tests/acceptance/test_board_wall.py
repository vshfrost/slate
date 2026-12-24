"""Кроки для features/board_wall.feature."""

import re
import socket
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from application.ports.played import Played
from application.ports.viewing import View
from application.ports.waitlist import WaitEntry
from bootstrap.api import create_app
from bootstrap.settings import Settings
from domain.identity.ids import UserId
from domain.works.work import Work
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from tests.support.clock import FakeClock
from tests.support.search import FakeCatalog
from tests.support.torrents import FakeDownloads, FakeStreamer, info_hash_of

scenarios("features/board_wall.feature")

_USER = UserId(UUID(int=1))


@dataclass
class World:
    response: Any = None
    works: dict[str, UUID] = field(default_factory=dict)
    counter: int = 0

    def next_id(self) -> UUID:
        self.counter += 1
        return UUID(int=0xA000 + self.counter)


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def uow(engine: Any) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def streamer(clock: FakeClock) -> FakeStreamer:
    return FakeStreamer(clock)


@pytest.fixture
def downloads() -> FakeDownloads:
    return FakeDownloads()


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
) -> TestClient:
    # Зовнішні сервіси — фейки: мережі в BDD нема.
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
    return TestClient(create_app(settings), base_url="http://192.168.1.20:8000")


def _at(stamp: str) -> datetime:
    return datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)


def _add_work(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    year: int,
    kind: str,
    other_title: str = "",
) -> UUID:
    """Твір створюється один раз: повторне додавання тієї ж назви бере наявний."""
    if title in world.works:
        return world.works[title]
    work_id = world.next_id()

    async def add() -> None:
        async with uow() as tx:
            await tx.works.add(
                Work(
                    id=work_id,
                    kind="tv" if kind == "tv" else "movie",
                    title=title,
                    other_title=other_title,
                    year=year,
                )
            )
            await tx.commit()

    portal.call(add)
    world.works[title] = work_id
    return work_id


def _add_view(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    *,
    link: str,
    title: str,
    at: str,
    work_id: UUID | None,
    series: bool = False,
) -> None:
    async def add() -> None:
        async with uow() as tx:
            await tx.viewing.add_view(
                View(
                    id=world.next_id(),
                    user_id=_USER,
                    title=title,
                    quality="1080p",
                    tracker="Toloka",
                    info_hash=info_hash_of(link),
                    watched_at=_at(at),
                    series=series,
                    work_id=work_id,
                )
            )
            await tx.commit()

    portal.call(add)


@given(parsers.parse('роздача "{link}" додана як "{title}" {year:d} "{at}"'))
def movie_added(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    title: str,
    year: int,
    at: str,
) -> None:
    work_id = _add_work(portal, uow, world, title, year, "movie")
    _add_view(portal, uow, world, link=link, title=title, at=at, work_id=work_id)


@given(
    parsers.parse('роздача "{link}" додана як "{title}" ("{other}") {year:d} "{at}"')
)
def movie_added_with_original(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    title: str,
    other: str,
    year: int,
    at: str,
) -> None:
    work_id = _add_work(portal, uow, world, title, year, "movie", other)
    _add_view(portal, uow, world, link=link, title=title, at=at, work_id=work_id)


@given(parsers.parse('роздача "{link}" додана як серіал "{title}" {year:d} "{at}"'))
def series_added(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    title: str,
    year: int,
    at: str,
) -> None:
    work_id = _add_work(portal, uow, world, title, year, "tv")
    _add_view(
        portal, uow, world, link=link, title=title, at=at, work_id=work_id, series=True
    )


@given(parsers.parse('роздача "{link}" додана без твору як "{title}" "{at}"'))
def unlinked_added(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    title: str,
    at: str,
) -> None:
    _add_view(portal, uow, world, link=link, title=title, at=at, work_id=None)


@given(parsers.parse("додано {count:d} різних тайтлів"))
def many_added(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, count: int
) -> None:
    for number in range(count):
        title = f"Тайтл {number:02d}"
        work_id = _add_work(portal, uow, world, title, 2000, "movie")
        _add_view(
            portal,
            uow,
            world,
            link=f"many-{number}",
            title=title,
            at=f"2026-01-01 10:{number:02d}",
            work_id=work_id,
        )


@given(parsers.parse('у твору "{title}" є копія постера'))
def has_poster(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str
) -> None:
    async def save() -> None:
        async with uow() as tx:
            await tx.works.save_poster(world.works[title], b"full", b"small")
            await tx.commit()

    portal.call(save)


@given(parsers.parse('у TorrServer є торент "{name}"'))
def torrserver_has(streamer: FakeStreamer, name: str) -> None:
    streamer.torrents[info_hash_of(name)] = name


@given("у TorrServer є тимчасовий торент перевірки")
def torrserver_check(streamer: FakeStreamer) -> None:
    streamer.torrents[info_hash_of("check")] = "slate-check"


@given(
    parsers.parse(
        'у qBittorrent є торент "{name}" у категорії "{category}" на {percent:d}%'
    )
)
def qbittorrent_has(
    downloads: FakeDownloads, name: str, category: str, percent: int
) -> None:
    downloads.put(
        info_hash_of(name), name=name, category=category, progress=percent / 100
    )


@given("TorrServer не відповідає")
def torrserver_down(streamer: FakeStreamer) -> None:
    streamer.down = True


@given("qBittorrent не відповідає")
def qbittorrent_down(downloads: FakeDownloads) -> None:
    downloads.down = True


def _add_played(portal: BlockingPortal, uow: UnitOfWorkFactory, played: Played) -> None:
    async def add() -> None:
        async with uow() as tx:
            await tx.played.add(played)
            await tx.commit()

    portal.call(add)


@given(parsers.parse('у історії переглянуто фільм "{title}" {year:d} "{at}"'))
def played_movie(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    year: int,
    at: str,
) -> None:
    _add_played(
        portal,
        uow,
        Played(
            id=world.next_id(),
            key=f"movie:{title}:{at}",
            kind="movie",
            title=title,
            year=year,
            season=None,
            last_episode=None,
            played_at=_at(at),
        ),
    )


@given(parsers.parse('у історії переглянуто серіал "{title}" сезон {season:d} "{at}"'))
def played_season(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    season: int,
    at: str,
) -> None:
    _add_played(
        portal,
        uow,
        Played(
            id=world.next_id(),
            key=f"season:{title}:{season}",
            kind="season",
            title=title,
            year=None,
            season=season,
            last_episode=3,
            played_at=_at(at),
        ),
    )


@given(parsers.parse('у історії переглянуто твір "{title}" "{at}"'))
def played_work(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    at: str,
) -> None:
    _add_played(
        portal,
        uow,
        Played(
            id=world.next_id(),
            key=f"movie:{title}:{at}",
            kind="movie",
            title=title,
            year=None,
            season=None,
            last_episode=None,
            played_at=_at(at),
            work_id=world.works[title],
        ),
    )


@given(parsers.parse('у листі очікування є "{title}" {year:d}'))
def waiting(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    year: int,
) -> None:
    async def add() -> None:
        async with uow() as tx:
            await tx.waitlist.add(
                WaitEntry(
                    id=world.next_id(),
                    kind="movie",
                    tmdb_id=777,
                    ua=title,
                    en=title,
                    year=year,
                    season=None,
                    added_at=_at("2026-01-01 10:00"),
                )
            )
            await tx.commit()

    portal.call(add)


@when("відкривають стіну")
def open_wall(client: TestClient, world: World) -> None:
    world.response = client.get("/board/titles")


@when(parsers.parse("відкривають стіну з limit {limit:d} і offset {offset:d}"))
def open_wall_page(client: TestClient, world: World, limit: int, offset: int) -> None:
    world.response = client.get(
        "/board/titles", params={"limit": limit, "offset": offset}
    )


FILTERS = {
    "На телевізорі": "tv",
    "Усе додане": "all",
    "Серіали": "series",
    "Переглянуте": "watched",
    "Скачуються": "downloading",
    "Інше": "other",
}


@when(parsers.parse('на стіні шукають "{query}"'))
def search_wall(client: TestClient, world: World, query: str) -> None:
    world.response = client.get("/board/titles", params={"q": query})


@when(parsers.parse('на стіні шукають "{query}" з limit {limit:d} і offset {offset:d}'))
def search_wall_page(
    client: TestClient, world: World, query: str, limit: int, offset: int
) -> None:
    world.response = client.get(
        "/board/titles", params={"q": query, "limit": limit, "offset": offset}
    )


@when(parsers.parse('на стіні шукають "{query}" з фільтром "{name}"'))
def search_wall_filtered(
    client: TestClient, world: World, query: str, name: str
) -> None:
    world.response = client.get(
        "/board/titles", params={"q": query, "filter": FILTERS[name]}
    )


@when(parsers.parse('відкривають стіну з фільтром "{name}"'))
def open_wall_filtered(client: TestClient, world: World, name: str) -> None:
    world.response = client.get("/board/titles", params={"filter": FILTERS[name]})


@then(parsers.parse("відповідь {status:d}"))
def status_is(world: World, status: int) -> None:
    assert world.response.status_code == status, world.response.text


def _items(world: World) -> list[dict[str, Any]]:
    assert world.response.status_code == 200, world.response.text
    items: list[dict[str, Any]] = world.response.json()["items"]
    return items


def _item(world: World, title: str) -> dict[str, Any]:
    found = [item for item in _items(world) if item["title"] == title]
    assert len(found) == 1, [item["title"] for item in _items(world)]
    return found[0]


@then(parsers.parse("на стіні по порядку: {titles}"))
def wall_order(world: World, titles: str) -> None:
    expected = re.findall(r'"([^"]*)"', titles)
    assert [item["title"] for item in _items(world)] == expected


@then(parsers.parse("на стіні {count:d} тайтлів"))
def wall_count(world: World, count: int) -> None:
    assert len(_items(world)) == count


@then("стіна порожня")
def wall_empty(world: World) -> None:
    assert _items(world) == []
    assert world.response.json()["total"] == 0


@then(parsers.parse("у відповіді всього {total:d}"))
def total_is(world: World, total: int) -> None:
    assert world.response.json()["total"] == total


def _badges(item: dict[str, Any]) -> list[str]:
    badges: list[str] = []
    if item["available"]:
        badges.append("доступно")
    if item["downloading"] is not None:
        badges.append(f"скачується {item['downloading']}%")
    if item["watched"]:
        badges.append("переглянуто")
    return badges or ["без значків"]


@then(parsers.parse('"{title}" має значки: {badges}'))
def has_badges(world: World, title: str, badges: str) -> None:
    assert _badges(_item(world, title)) == badges.split(", ")


@then(parsers.parse('у "{title}" нема постера'))
def no_poster(world: World, title: str) -> None:
    assert _item(world, title)["poster"] is None


@then(parsers.parse('у "{title}" постер — мала копія slate'))
def small_poster(world: World, title: str) -> None:
    work_id = world.works[title]
    assert _item(world, title)["poster"] == f"/works/{work_id}/poster?size=small"


@then(parsers.parse("недоступне: {names}"))
def unavailable(world: World, names: str) -> None:
    codes = {"TorrServer": "torrserver", "qBittorrent": "qbittorrent"}
    expected = [codes[name.strip()] for name in names.split(",")]
    assert world.response.status_code == 200, world.response.text
    assert world.response.json()["unavailable"] == expected


@then("нічого недоступного нема")
def nothing_unavailable(world: World) -> None:
    assert world.response.status_code == 200, world.response.text
    assert world.response.json()["unavailable"] == []
