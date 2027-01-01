"""Кроки для features/board_wall.feature."""

import re
import socket
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from starlette.testclient import TestClient

from application.ports.board import BoardEvent
from application.ports.media import CardDetails
from application.ports.messenger import NoticeKind
from application.ports.played import Played
from application.ports.series import SeriesWatch
from application.ports.viewing import View
from application.ports.waitlist import WaitEntry
from bootstrap.api import create_app
from bootstrap.settings import Settings
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.releases.download_problem import TorrentState
from domain.works.work import Work
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from tests.support.clock import FakeClock
from tests.support.search import FakeCatalog
from tests.support.torrents import FakeDownloads, FakeStreamer, info_hash_of

scenarios("features/board_wall.feature")
scenarios("features/board_wall_filters.feature")
scenarios("features/board_wall_order.feature")
scenarios("features/board_wall_compat.feature")
scenarios("features/board_wall_genres.feature")

_USER = UserId(UUID(int=1))


@dataclass
class World:
    response: Any = None
    pages: list[list[str]] = field(default_factory=list)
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
) -> Iterator[TestClient]:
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
    # `with` запускає lifespan, який закриває пул з'єднань застосунку.
    with TestClient(
        create_app(settings), base_url="http://192.168.1.20:8000"
    ) as client:
        yield client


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
    channel: Channel | None = None,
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
                    channel=channel,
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


@given(parsers.parse('роздача "{link}" додана як "{title}" {year:d} "{at}" з Telegram'))
def movie_added_from_telegram(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    title: str,
    year: int,
    at: str,
) -> None:
    work_id = _add_work(portal, uow, world, title, year, "movie")
    _add_view(
        portal,
        uow,
        world,
        link=link,
        title=title,
        at=at,
        work_id=work_id,
        channel=Channel.TELEGRAM,
    )


@given(
    parsers.parse(
        'роздача "{link}" додана як серіал "{title}" {year:d} "{at}" з Telegram'
    )
)
def series_added_from_telegram(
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
        portal,
        uow,
        world,
        link=link,
        title=title,
        at=at,
        work_id=work_id,
        series=True,
        channel=Channel.TELEGRAM,
    )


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


@given(parsers.parse('твір "{title}" додано з листа очікування'))
def from_waitlist(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str
) -> None:
    _add_work(portal, uow, world, title, 2000, "movie")

    async def mark() -> None:
        async with uow() as tx:
            await tx.waitlist.mark_added(
                WaitEntry(
                    id=world.next_id(),
                    kind="movie",
                    tmdb_id=777,
                    ua=title,
                    en=title,
                    year=2000,
                    season=None,
                    added_at=_at("2026-01-01 10:00"),
                )
            )
            await tx.commit()

    portal.call(mark)

    # Твір має tmdb_id, за яким стіна впізнає «з листа».
    async def link_tmdb() -> None:
        async with uow() as tx:
            await tx.session.execute(
                text("UPDATE works SET tmdb_id = 777 WHERE id = :id"),
                {"id": world.works[title]},
            )
            await tx.commit()

    portal.call(link_tmdb)


@given(
    parsers.parse(
        "додано {count:d} тайтлів: кожен третій на телевізорі, деякі з однаковим часом"
    )
)
def many_mixed(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    world: World,
    count: int,
) -> None:
    for number in range(count):
        title = f"Тайтл {number:02d}"
        work_id = _add_work(portal, uow, world, title, 2000, "movie")
        # Кожні чотири тайтли мають один час: порядок мусить бути однозначним і за рівної дати.
        _add_view(
            portal,
            uow,
            world,
            link=f"mixed-{number}",
            title=title,
            at=f"2026-01-01 10:{number // 4:02d}",
            work_id=work_id,
        )
        if number % 3 == 0:
            streamer.torrents[info_hash_of(f"mixed-{number}")] = title


@given(
    parsers.parse(
        'стежимо за роздачею "{link}": сезон {season:d}, серій {have:d} з {total:d}, нових {fresh:d}'
    )
)
def watching(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    season: int,
    have: int,
    total: int,
    fresh: int,
) -> None:
    now = _at("2026-03-01 10:00")
    watch = SeriesWatch(
        id=world.next_id(),
        info_hash=info_hash_of(link),
        release_title=f"Рік S{season:02d} 2024 1080p",
        torrent_url="https://prowlarr.test/1/download?link=x",
        name="Рік",
        year=2024,
        season=season,
        have=have,
        total=total,
        added_at=now,
        changed_at=now,
        fresh=tuple(
            f"shows/Рік/Season {season:02d}/E{n:02d}.strm" for n in range(fresh)
        ),
    )

    async def add() -> None:
        async with uow() as tx:
            await tx.series.add(watch)
            await tx.commit()

    portal.call(add)


@given(parsers.parse('роздача "{link}" замінена новішою'))
def replaced(portal: BlockingPortal, uow: UnitOfWorkFactory, link: str) -> None:
    async def mark() -> None:
        async with uow() as tx:
            await tx.session.execute(
                text("UPDATE views SET replaced_at = now() WHERE info_hash = :hash"),
                {"hash": info_hash_of(link)},
            )
            await tx.commit()

    portal.call(mark)


@given("у дзвіночку є непрочитане сповіщення")
def unread_notice(portal: BlockingPortal, uow: UnitOfWorkFactory, world: World) -> None:
    async def add() -> None:
        async with uow() as tx:
            await tx.board.add(
                BoardEvent(
                    id=world.next_id(),
                    created_at=datetime.now(UTC),
                    title="⬇️ готово в Jellyfin",
                    text="Дюна",
                    notice=NoticeKind.DOWNLOADED,
                ),
                channels=[],
            )
            await tx.commit()

    portal.call(add)


@given(
    parsers.parse(
        'у qBittorrent є торент "{name}" у категорії "{category}" на {percent:d}% з помилкою'
    )
)
def qbittorrent_error(
    downloads: FakeDownloads, name: str, category: str, percent: int
) -> None:
    downloads.put(
        info_hash_of(name),
        name=name,
        category=category,
        progress=percent / 100,
        state=TorrentState.ERROR,
    )


@given(
    parsers.parse(
        'у qBittorrent є торент "{name}" у категорії "{category}" на {percent:d}% без даних {minutes:d} хвилин'
    )
)
def qbittorrent_stalled(
    downloads: FakeDownloads, name: str, category: str, percent: int, minutes: int
) -> None:
    downloads.put(
        info_hash_of(name),
        name=name,
        category=category,
        progress=percent / 100,
        idle_seconds=minutes * 60,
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


def _query(query: str) -> dict[str, str]:
    return dict(pair.split("=", 1) for pair in query.split("&"))


@when(parsers.parse('відкривають стіну з параметрами "{query}"'))
def open_wall_with(client: TestClient, world: World, query: str) -> None:
    world.response = client.get("/board/titles", params=_query(query))


@when(parsers.parse('стіну з параметрами "{query}" читають порціями по {size:d}'))
def read_in_portions_with(
    client: TestClient, world: World, query: str, size: int
) -> None:
    world.pages = []
    offset = 0
    while True:
        response = client.get(
            "/board/titles", params={**_query(query), "limit": size, "offset": offset}
        )
        assert response.status_code == 200, response.text
        items = response.json()["items"]
        if not items:
            break
        world.pages.append([item["id"] for item in items])
        offset += size
    world.response = client.get("/board/titles", params={**_query(query), "limit": 200})


@when(parsers.parse('відкривають стіну з фільтром "{name}"'))
def open_wall_filtered(client: TestClient, world: World, name: str) -> None:
    world.response = client.get("/board/titles", params={"filter": FILTERS[name]})


@when("стіну читають порціями по 24")
def read_in_portions(client: TestClient, world: World) -> None:
    world.pages = []
    offset = 0
    while True:
        response = client.get("/board/titles", params={"limit": 24, "offset": offset})
        assert response.status_code == 200, response.text
        items = response.json()["items"]
        if not items:
            break
        world.pages.append([item["id"] for item in items])
        offset += 24
    world.response = client.get("/board/titles", params={"limit": 200})


@when(parsers.parse('відкривають картку "{title}"'))
def open_card(client: TestClient, world: World, title: str) -> None:
    response = client.get(f"/board/titles/{world.works[title]}")
    assert response.status_code == 200, response.text


@when("стіну відкриває інший пристрій")
def other_device_opens_wall(client: TestClient, world: World) -> None:
    # Стан лежить на сервері: другий пристрій не має нічого спільного з першим, крім адреси.
    client.cookies.clear()
    world.response = client.get("/board/titles", headers={"User-Agent": "other-device"})


@when("сповіщення прочитано")
def read_notices(client: TestClient) -> None:
    assert client.post("/board/notifications/read").status_code == 204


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


@given(
    parsers.parse(
        "додано {count:d} тайтлів із різними роками, переглядами й доступністю"
    )
)
def many_varied(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    world: World,
    count: int,
) -> None:
    """Тайтл N: рік 1990+N, додано о 10:N, на телевізорі кожен третій, переглянуто кожен парний о 11:N."""
    for number in range(count):
        title = f"Тайтл {number:02d}"
        work_id = _add_work(portal, uow, world, title, 1990 + number, "movie")
        _add_view(
            portal,
            uow,
            world,
            link=f"varied-{number}",
            title=title,
            at=f"2026-01-01 10:{number:02d}",
            work_id=work_id,
        )
        if number % 3 == 0:
            streamer.torrents[info_hash_of(f"varied-{number}")] = title
        if number % 2 == 0:
            _add_played(
                portal,
                uow,
                Played(
                    id=world.next_id(),
                    key=f"movie:{title}",
                    kind="movie",
                    title=title,
                    year=1990 + number,
                    season=None,
                    last_episode=None,
                    played_at=_at(f"2026-01-02 11:{number:02d}"),
                ),
            )


@then(parsers.parse("на початку стіни: {titles}"))
def wall_starts(world: World, titles: str) -> None:
    expected = re.findall(r'"([^"]*)"', titles)
    assert [item["title"] for item in _items(world)][: len(expected)] == expected


@then(parsers.parse('на стіні є "{title}"'))
def wall_has(world: World, title: str) -> None:
    assert title in [item["title"] for item in _items(world)]


@then(parsers.parse('на стіні нема "{title}"'))
def wall_lacks(world: World, title: str) -> None:
    assert title not in [item["title"] for item in _items(world)]


@then(parsers.parse('у "{title}" тип "{kind}"'))
def has_kind(world: World, title: str, kind: str) -> None:
    assert _item(world, title)["kind"] == kind


@then(parsers.parse('у "{title}" тип невідомий'))
def has_no_kind(world: World, title: str) -> None:
    item = _item(world, title)
    assert "kind" in item
    assert item["kind"] is None


@then("у кожного тайтла рівно ті поля, що й були, плюс kind")
def fields_as_before_plus_kind(world: World) -> None:
    before = {
        "id",
        "title",
        "year",
        "poster",
        "available",
        "downloading",
        "watched",
        "found",
        "wishlist",
        "unopened",
        "new_episodes",
        "problem",
    }
    items = _items(world)
    assert items
    for item in items:
        assert set(item) == before | {"kind"}, item


@then(
    parsers.parse(
        "порції по {size:d} разом без дублів і пропусків дають усі {total:d} тайтлів"
    )
)
def portions_of_complete(world: World, size: int, total: int) -> None:
    ids = [item_id for page in world.pages for item_id in page]
    assert len(ids) == total, len(ids)
    assert len(set(ids)) == total, "є дублі"
    assert [len(page) for page in world.pages[:-1]] == [size] * (len(world.pages) - 1)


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


@then(parsers.parse('у "{title}" постер — повна копія slate'))
def full_poster(world: World, title: str) -> None:
    work_id = world.works[title]
    assert _item(world, title)["poster"] == f"/works/{work_id}/poster"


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


@then(parsers.parse("порцій {count:d}"))
def portions_count(world: World, count: int) -> None:
    assert len(world.pages) == count, [len(page) for page in world.pages]


@then(parsers.parse("порції разом без дублів і пропусків дають усі {total:d} тайтлів"))
def portions_complete(world: World, total: int) -> None:
    ids = [item_id for page in world.pages for item_id in page]
    assert len(ids) == total, len(ids)
    assert len(set(ids)) == total, "є дублі"
    assert [len(page) for page in world.pages[:-1]] == [24] * (len(world.pages) - 1)


@then("порції разом дають той самий порядок, що й один запит")
def portions_in_order(world: World) -> None:
    ids = [item_id for page in world.pages for item_id in page]
    assert ids == [item["id"] for item in _items(world)]


@then(parsers.parse("стіна без тайтлів, а всього {total:d}"))
def empty_page(world: World, total: int) -> None:
    assert _items(world) == []
    assert world.response.json()["total"] == total


@then(parsers.parse('"{title}" ще не відкрито'))
def unopened(world: World, title: str) -> None:
    assert _item(world, title).get("unopened") is True


@then(parsers.parse('"{title}" вже відкрито'))
def opened(world: World, title: str) -> None:
    assert _item(world, title).get("unopened") is False


@then(parsers.parse('"{title}" недоступний і без станів'))
def unavailable_without_states(world: World, title: str) -> None:
    item = _item(world, title)
    assert item["available"] is False
    assert item.get("unopened") is False
    assert item.get("new_episodes") is False
    assert item.get("problem") is None
    assert item["downloading"] is None


@then(parsers.parse('"{title}" має нові серії'))
def has_new_episodes(world: World, title: str) -> None:
    assert _item(world, title).get("new_episodes") is True


@then(parsers.parse('"{title}" без нових серій'))
def no_new_episodes(world: World, title: str) -> None:
    assert _item(world, title).get("new_episodes") is False


@then(parsers.parse('у відповіді для "{title}" нема кількості нових серій'))
def no_episode_count(world: World, title: str) -> None:
    item = _item(world, title)
    assert item.get("new_episodes") is True
    assert set(item) == {
        "id",
        "title",
        "year",
        "poster",
        "available",
        "downloading",
        "watched",
        "found",
        "wishlist",
        "unopened",
        "new_episodes",
        "problem",
        "kind",
    }


@then(parsers.parse('у "{title}" помилка "{kind}": "{reason}"'))
def has_problem(world: World, title: str, kind: str, reason: str) -> None:
    item = _item(world, title)
    assert item.get("problem") == {"kind": kind, "reason": reason}


@then(parsers.parse('у "{title}" помилки нема'))
def no_problem(world: World, title: str) -> None:
    assert _item(world, title).get("problem") is None


@then(parsers.parse("у дзвіночку непрочитаних {count:d}"))
def unread_notices(client: TestClient, count: int) -> None:
    response = client.get("/board/notifications")
    assert response.status_code == 200, response.text
    assert response.json()["unread"] == count


@then(parsers.parse("у цьому порядку спершу {count:d} доступних, потім решта"))
def available_first(world: World, count: int) -> None:
    flags = [item["available"] for item in _items(world)]
    assert flags == [True] * count + [False] * (len(flags) - count)


def _genre_names(listing: str) -> list[str]:
    return re.findall(r'"([^"]*)"', listing)


def _set_genres(
    portal: BlockingPortal, uow: UnitOfWorkFactory, work_id: UUID, names: str
) -> None:
    async def save() -> None:
        async with uow() as tx:
            await tx.works.set_card_details(
                work_id,
                CardDetails(genres=_genre_names(names)),
                _at("2026-01-01 10:00"),
            )
            await tx.commit()

    portal.call(save)


@given(parsers.parse('у твору "{title}" жанри з джерела: {names}'))
def work_genres(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str, names: str
) -> None:
    _set_genres(portal, uow, world.works[title], names)


@given(
    parsers.parse('твір "{title}" з жанрами з джерела {names} не додано до колекції')
)
def work_out_of_collection(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str, names: str
) -> None:
    work_id = _add_work(portal, uow, world, title, 2000, "movie")
    _set_genres(portal, uow, work_id, names)


@when("відкривають перелік жанрів")
def open_genres(client: TestClient, world: World) -> None:
    world.response = client.get("/board/genres")


@then(parsers.parse("перелік жанрів: {names}"))
def genres_listed(world: World, names: str) -> None:
    assert world.response.status_code == 200, world.response.text
    assert world.response.json() == {"items": _genre_names(names)}


@then(parsers.parse('в переліку жанрів нема "{name}"'))
def genre_not_listed(world: World, name: str) -> None:
    assert world.response.status_code == 200, world.response.text
    assert name not in world.response.json()["items"]
