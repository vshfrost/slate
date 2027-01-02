"""Кроки для features/board_title_links.feature: id TMDB, автопошук і активні сезони в картці тайтла."""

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
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.testclient import TestClient

from application.ports.played import Played
from application.ports.viewing import View
from application.ports.waitlist import Auto, Offer, WaitEntry
from bootstrap.api import create_app
from bootstrap.settings import Settings
from domain.identity.ids import UserId
from domain.works.work import Work
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from tests.support.clock import FakeClock
from tests.support.search import FakeCatalog
from tests.support.torrents import FakeDownloads, FakeStreamer, info_hash_of

scenarios("features/board_title_links.feature")

_USER = UserId(UUID(int=1))
_AT = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)


@dataclass
class World:
    response: Any = None
    work: UUID | None = None  # твір, до якого додаються роздачі
    counter: int = 0
    names: dict[int, str] = field(default_factory=dict)  # id TMDB → назва твору

    def next_id(self) -> UUID:
        self.counter += 1
        return UUID(int=0xE000 + self.counter)


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def uow(engine: Any) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch, database_url: str, clock: FakeClock
) -> Iterator[TestClient]:
    monkeypatch.setattr("bootstrap.container.build_catalog", lambda *_: FakeCatalog())
    monkeypatch.setattr(
        "bootstrap.container.TorrServer", lambda **_: FakeStreamer(clock)
    )
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: FakeDownloads()
    )
    monkeypatch.setattr(socket, "gethostname", lambda: "slate-box")
    monkeypatch.setattr("bootstrap.container.SystemClock", lambda: clock)
    settings = Settings(
        environment="test",
        database_url=SecretStr(database_url),
        lan_ip="192.168.1.20",
    )
    with TestClient(
        create_app(settings), base_url="http://192.168.1.20:8000"
    ) as client:
        yield client


def _on_wall(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    *,
    title: str,
    kind: str,
    tmdb_id: int | None,
) -> None:
    work_id = world.next_id()
    world.work = work_id
    if tmdb_id is not None:
        world.names[tmdb_id] = title

    async def add() -> None:
        async with uow() as tx:
            await tx.works.add(
                Work(id=work_id, kind=kind, title=title, year=2021, tmdb_id=tmdb_id)  # type: ignore[arg-type]
            )
            await tx.played.add(
                Played(
                    id=world.next_id(),
                    key=f"{kind}:{title}",
                    kind="movie" if kind == "movie" else "season",
                    title=title,
                    year=2021,
                    season=None if kind == "movie" else 1,
                    last_episode=None,
                    played_at=_AT,
                    work_id=work_id,
                )
            )
            await tx.commit()

    portal.call(add)


@given(parsers.parse('на стіні фільм "{title}" з id TMDB {tmdb:d}'))
def movie_on_wall(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str, tmdb: int
) -> None:
    _on_wall(portal, uow, world, title=title, kind="movie", tmdb_id=tmdb)


@given(parsers.parse('на стіні фільм "{title}" без id TMDB'))
def movie_without_tmdb(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str
) -> None:
    _on_wall(portal, uow, world, title=title, kind="movie", tmdb_id=None)


@given(parsers.parse('на стіні серіал "{title}" з id TMDB {tmdb:d}'))
def series_on_wall(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str, tmdb: int
) -> None:
    _on_wall(portal, uow, world, title=title, kind="tv", tmdb_id=tmdb)


def _add_view(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    title: str,
    work_id: UUID | None,
) -> None:
    view = View(
        id=world.next_id(),
        user_id=_USER,
        title=title,
        quality="1080p",
        tracker="Toloka",
        info_hash=info_hash_of(link),
        watched_at=_AT,
        work_id=work_id,
    )

    async def add() -> None:
        async with uow() as tx:
            await tx.viewing.add_view(view)
            await tx.commit()

    portal.call(add)


@given(parsers.parse('у журналі є роздача "{title}" без твору'))
def release_without_work(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str
) -> None:
    _add_view(portal, uow, world, title, f"{title} 1080p", None)


@given(parsers.parse('роздача "{link}" "{title}" активна'))
def active_release(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, link: str, title: str
) -> None:
    _add_view(portal, uow, world, link, title, world.work)


@given(parsers.parse('роздача "{link}" замінена новішою'))
def replaced_release(portal: BlockingPortal, engine: AsyncEngine, link: str) -> None:
    async def run() -> None:
        async with engine.begin() as conn:
            await conn.execute(
                text("UPDATE views SET replaced_at = now() WHERE info_hash = :h"),
                {"h": info_hash_of(link)},
            )

    portal.call(run)


def _wait(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    *,
    tmdb: int,
    season: int,
    found: bool = False,
    adding: bool = False,
) -> None:
    name = world.names.get(tmdb, f"Тайтл {tmdb}")
    entry_id = world.next_id()
    entry = WaitEntry(
        id=entry_id,
        kind="tv",
        tmdb_id=tmdb,
        ua=name,
        en=name,
        year=2021,
        season=season,
        added_at=_AT,
        offer=Offer(id=world.next_id(), rows=()) if found else None,
        auto=Auto(state="adding") if adding else None,
    )

    async def add() -> None:
        async with uow() as tx:
            await tx.waitlist.add(entry)
            await tx.commit()

    portal.call(add)


@given(parsers.parse("автопошук тайтла з id TMDB {tmdb:d}, сезон {season:d}"))
def wait_plain(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, tmdb: int, season: int
) -> None:
    _wait(portal, uow, world, tmdb=tmdb, season=season)


@given(
    parsers.parse("автопошук тайтла з id TMDB {tmdb:d}, сезон {season:d}, додається")
)
def wait_adding(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, tmdb: int, season: int
) -> None:
    _wait(portal, uow, world, tmdb=tmdb, season=season, adding=True)


@given(
    parsers.parse(
        "автопошук тайтла з id TMDB {tmdb:d}, сезон {season:d}, знайшов роздачі"
    )
)
def wait_found(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, tmdb: int, season: int
) -> None:
    _wait(portal, uow, world, tmdb=tmdb, season=season, found=True)


@when(parsers.parse('відкривають картку "{title}"'))
def open_card(client: TestClient, world: World, title: str) -> None:
    wall = client.get("/board/titles").json()["items"]
    found = [item for item in wall if item["title"] == title]
    assert len(found) == 1, [item["title"] for item in wall]
    world.response = client.get(f"/board/titles/{found[0]['id']}")


def _card(world: World) -> dict[str, Any]:
    assert world.response.status_code == 200, world.response.text
    card: dict[str, Any] = world.response.json()
    return card


def _field(world: World, name: str) -> Any:
    card = _card(world)
    assert name in card, f"у картці нема поля «{name}»"
    return card[name]


@then(parsers.parse("відповідь {status:d}"))
def status_is(world: World, status: int) -> None:
    assert world.response.status_code == status, world.response.text


@then(parsers.parse("id TMDB картки {tmdb:d}"))
def tmdb_is(world: World, tmdb: int) -> None:
    assert _field(world, "tmdb_id") == tmdb


@then("id TMDB картки невідомий")
def tmdb_unknown(world: World) -> None:
    assert _field(world, "tmdb_id") is None


@then("посилання картки точне")
def link_exact(world: World) -> None:
    assert _field(world, "tmdb_exact") is True


@then("посилання картки не точне")
def link_not_exact(world: World) -> None:
    assert _field(world, "tmdb_exact") is False


@then(parsers.parse("автопошуків у картці {count:d}"))
def waits_count(world: World, count: int) -> None:
    assert len(_field(world, "waits")) == count


def _wait_of(world: World, season: int) -> dict[str, Any]:
    found = [w for w in _field(world, "waits") if w["season"] == season]
    assert len(found) == 1, _field(world, "waits")
    wait: dict[str, Any] = found[0]
    assert set(wait) == {"id", "season", "state", "stage"}, wait
    assert isinstance(wait["id"], str)
    assert wait["id"]
    return wait


@then(parsers.parse('автопошук сезону {season:d} чекає, етап "{stage}"'))
def wait_waiting(world: World, season: int, stage: str) -> None:
    wait = _wait_of(world, season)
    assert (wait["state"], wait["stage"]) == ("waiting", stage)


@then(parsers.parse('автопошук сезону {season:d} знайшов, етап "{stage}"'))
def wait_found_then(world: World, season: int, stage: str) -> None:
    wait = _wait_of(world, season)
    assert (wait["state"], wait["stage"]) == ("found", stage)


@then(parsers.parse("активні сезони картки: {seasons}"))
def active_seasons(world: World, seasons: str) -> None:
    expected = [] if seasons == "нема" else [int(s) for s in seasons.split(",")]
    assert _field(world, "active_seasons") == expected
