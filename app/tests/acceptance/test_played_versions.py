"""Кроки для features/played_versions.feature."""

import socket
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from application.played.record import PlaybackEvent, RecordPlayback
from application.ports.viewing import View
from bootstrap.api import create_app
from bootstrap.settings import Settings
from domain.identity.ids import UserId
from domain.viewing.download_result import DownloadResult
from domain.works.work import Work
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.playback import FakePlayback
from tests.support.search import FakeCatalog
from tests.support.torrents import FakeDownloads, FakeStreamer, info_hash_of

scenarios("features/played_versions.feature")

_USER = UserId(UUID(int=1))


@dataclass
class World:
    response: Any = None
    works: dict[str, UUID] = field(default_factory=dict)
    counter: int = 0

    def next_id(self) -> UUID:
        self.counter += 1
        return UUID(int=0xC000 + self.counter)


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def uow(engine: Any) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def record(uow: UnitOfWorkFactory, ids: SequentialIds) -> RecordPlayback:
    return RecordPlayback(uow=uow, ids=ids)


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch, database_url: str, clock: FakeClock
) -> Iterator[TestClient]:
    # Зовнішні сервіси — фейки: мережі в BDD нема.
    monkeypatch.setattr("bootstrap.container.build_catalog", lambda *_: FakeCatalog())
    monkeypatch.setattr(
        "bootstrap.container.TorrServer", lambda **_: FakeStreamer(clock)
    )
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: FakeDownloads()
    )
    monkeypatch.setattr(
        "bootstrap.container.JellyfinPlayback", lambda **_: FakePlayback()
    )
    monkeypatch.setattr(socket, "gethostname", lambda: "slate-box")
    monkeypatch.setattr("bootstrap.container.SystemClock", lambda: clock)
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


def _work(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    year: int,
    kind: Literal["movie", "tv"],
) -> UUID:
    if title in world.works:
        return world.works[title]
    work_id = world.next_id()

    async def add() -> None:
        async with uow() as tx:
            await tx.works.add(
                Work(id=work_id, kind=kind, title=title, year=year, tmdb_id=None)
            )
            await tx.commit()

    portal.call(add)
    world.works[title] = work_id
    return work_id


def _view(
    world: World,
    *,
    work_id: UUID,
    title: str,
    link: str,
    quality: str,
    at: str,
    series: bool,
    downloaded: bool = False,
    season: int | None = None,
) -> View:
    return View(
        id=world.next_id(),
        user_id=_USER,
        title=title,
        quality=quality,
        tracker="Toloka",
        info_hash=info_hash_of(link),
        watched_at=_at(at),
        series=series,
        work_id=work_id,
        downloaded=downloaded,
        season=season,
    )


async def _save(
    uow: UnitOfWorkFactory, view: View, result: DownloadResult | None
) -> None:
    async with uow() as tx:
        await tx.viewing.add_view(view)
        if result is not None:
            await tx.viewing.finish_download(view.id, result)
        await tx.commit()


@given(
    parsers.parse(
        'фільм "{title}" {year:d}: стрім "{link}" якості "{quality}" додано "{at}"'
    )
)
def movie_stream(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    year: int,
    link: str,
    quality: str,
    at: str,
) -> None:
    work_id = _work(portal, uow, world, title, year, "movie")
    view = _view(
        world,
        work_id=work_id,
        title=f"{title} · {year} · {quality}",
        link=link,
        quality=quality,
        at=at,
        series=False,
    )
    portal.call(_save, uow, view, None)


@given(
    parsers.parse(
        'фільм "{title}" {year:d}: скачування "{link}" якості "{quality}" додано "{at}", '
        "скачалось за {minutes:d} хв"
    )
)
def movie_download(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    year: int,
    link: str,
    quality: str,
    at: str,
    minutes: int,
) -> None:
    work_id = _work(portal, uow, world, title, year, "movie")
    view = _view(
        world,
        work_id=work_id,
        title=f"{title} · {year} · {quality}",
        link=link,
        quality=quality,
        at=at,
        series=False,
        downloaded=True,
    )
    result = DownloadResult(complete=True, seconds=minutes * 60)
    portal.call(_save, uow, view, result)


@given(
    parsers.parse(
        'серіал "{title}": стрім "{link}" сезону {season:d} якості "{quality}" додано "{at}"'
    )
)
def series_stream(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    link: str,
    season: int,
    quality: str,
    at: str,
) -> None:
    work_id = _work(portal, uow, world, title, 2022, "tv")
    view = _view(
        world,
        work_id=work_id,
        title=f"{title} · S{season:02d} · 2022 · {quality}",
        link=link,
        quality=quality,
        at=at,
        series=True,
        season=season,
    )
    portal.call(_save, uow, view, None)


@given(parsers.parse('стрім "{link}" замінено "{at}"'))
def stream_replaced(
    portal: BlockingPortal, uow: UnitOfWorkFactory, link: str, at: str
) -> None:
    async def replace() -> None:
        async with uow() as tx:
            await tx.viewing.replace_streams({info_hash_of(link)}, at=_at(at))
            await tx.commit()

    portal.call(replace)


@given(parsers.parse('скачування "{link}" прибрано заміною "{at}"'))
def download_retired(
    portal: BlockingPortal, uow: UnitOfWorkFactory, link: str, at: str
) -> None:
    async def retire() -> None:
        async with uow() as tx:
            await tx.viewing.retire_download(info_hash_of(link), at=_at(at))
            await tx.commit()

    portal.call(retire)


def _send(portal: BlockingPortal, record: RecordPlayback, event: PlaybackEvent) -> None:
    portal.call(record.execute, event)


@given(parsers.parse('фільм "{title}" {year:d} додивились до кінця "{at}"'))
@when(parsers.parse('фільм "{title}" {year:d} додивились до кінця "{at}"'))
def movie_finished(
    portal: BlockingPortal, record: RecordPlayback, title: str, year: int, at: str
) -> None:
    _send(
        portal,
        record,
        PlaybackEvent(
            notification_type="PlaybackStop",
            item_type="Movie",
            played_to_completion=True,
            name=title,
            year=year,
            at=_at(at),
        ),
    )


@given(
    parsers.parse(
        'серію {episode:d} сезону {season:d} серіалу "{series}" додивились до кінця "{at}"'
    )
)
@when(
    parsers.parse(
        'серію {episode:d} сезону {season:d} серіалу "{series}" додивились до кінця "{at}"'
    )
)
def episode_finished(
    portal: BlockingPortal,
    record: RecordPlayback,
    episode: int,
    season: int,
    series: str,
    at: str,
) -> None:
    _send(
        portal,
        record,
        PlaybackEvent(
            notification_type="PlaybackStop",
            item_type="Episode",
            played_to_completion=True,
            name=f"Серія {episode}",
            year=2022,
            series_name=series,
            season=season,
            episode=episode,
            at=_at(at),
        ),
    )


@when(parsers.parse('відкривають картку "{title}"'))
def open_card(client: TestClient, world: World, title: str) -> None:
    wall = client.get("/board/titles").json()["items"]
    found = [item for item in wall if item["title"] == title]
    assert len(found) == 1, [item["title"] for item in wall]
    world.response = client.get(f"/board/titles/{found[0]['id']}")


def _groups(world: World) -> list[dict[str, Any]]:
    assert world.response.status_code == 200, world.response.text
    groups: list[dict[str, Any]] | None = world.response.json().get("plays")
    assert groups is not None, "картка не віддає перегляди за версіями"
    return groups


def _group(world: World, number: int) -> dict[str, Any]:
    groups = _groups(world)
    assert len(groups) >= number, groups
    return groups[number - 1]


@then(parsers.parse("груп версій у перегляді: {count:d}"))
def group_count(world: World, count: int) -> None:
    assert len(_groups(world)) == count


@then(
    parsers.parse(
        'в групі {number:d} роздача "{link}" якості "{quality}", {method}, {state}'
    )
)
def group_release(
    world: World, number: int, link: str, quality: str, method: str, state: str
) -> None:
    version = _group(world, number)["version"]
    assert version is not None, "версія невідома"
    assert version["hash"] == info_hash_of(link)
    assert version["quality"] == quality
    assert version["method"] == {"стрім": "stream", "скачування": "download"}[method]
    assert version["replaced"] is (state == "замінена")


@then(parsers.parse('в групі {number:d} назва роздачі "{name}"'))
def group_name(world: World, number: int, name: str) -> None:
    version = _group(world, number)["version"]
    assert version is not None
    assert version["name"] == name


@then(parsers.parse("група {number:d} без версії"))
def group_unknown(world: World, number: int) -> None:
    assert _group(world, number)["version"] is None


def _expected(stamps: str) -> list[tuple[int | None, int | None, datetime]]:
    expected: list[tuple[int | None, int | None, datetime]] = []
    for token in (part.strip() for part in stamps.split(",")):
        if token.startswith("S"):
            marker, date, time = token.split(" ")
            season, episode = marker[1:].split("E")
            expected.append((int(season), int(episode), _at(f"{date} {time}")))
        else:
            expected.append((None, None, _at(token)))
    return expected


@then(parsers.parse("в групі {number:d} перегляди: {stamps}"))
def group_views(world: World, number: int, stamps: str) -> None:
    views = _group(world, number)["views"]
    found = [
        (v["season"], v["episode"], datetime.fromisoformat(v["at"])) for v in views
    ]
    assert found == _expected(stamps)
