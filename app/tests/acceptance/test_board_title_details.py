"""Кроки для features/board_title_details*.feature: картка тайтла з каталогом на справжньому адаптері й фейкових сервісах."""

import logging
import re
import socket
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.testclient import TestClient

from application.ports.played import Played
from bootstrap.api import create_app
from bootstrap.settings import Settings
from domain.works.work import Work
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.media.jellyfin_catalog import JellyfinCatalog
from infrastructure.media.tvmaze import TvmazeShows
from infrastructure.media.wikidata import WikidataRuntimes
from tests.support.clock import FakeClock
from tests.support.jellyfin_catalog import API_KEY, BASE_URL, FakeJellyfinSearch
from tests.support.jellyfin_catalog import Work as CatalogWork
from tests.support.playback import FakePlayback
from tests.support.search import FakeCatalog
from tests.support.torrents import FakeDownloads, FakeStreamer
from tests.support.tvmaze import BASE_URL as TVMAZE_URL
from tests.support.tvmaze import FakeTvmaze, Show
from tests.support.wikidata import BASE_URL as WIKIDATA_URL
from tests.support.wikidata import FakeWikidata
from tests.support.work_genres import linked_names

scenarios(
    "features/board_title_details.feature",
    "features/board_title_details_missing.feature",
    "features/board_catalog_seasons_tvmaze.feature",
    "features/board_title_genres.feature",
)


@dataclass
class World:
    response: Any = None
    stored_overview: str = ""
    counter: int = 0
    # Скільки запитів до Jellyfin і Wikidata було після першого відкриття картки.
    after_first: tuple[int, int] = (0, 0)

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
def catalog() -> FakeCatalog:
    return FakeCatalog()


@pytest.fixture
def jellyfin() -> FakeJellyfinSearch:
    return FakeJellyfinSearch()


@pytest.fixture
def wikidata() -> FakeWikidata:
    return FakeWikidata()


@pytest.fixture
def tvmaze() -> FakeTvmaze:
    return FakeTvmaze()


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    clock: FakeClock,
    catalog: FakeCatalog,
    jellyfin: FakeJellyfinSearch,
    wikidata: FakeWikidata,
    tvmaze: FakeTvmaze,
) -> Iterator[TestClient]:
    streamer, downloads, playback = FakeStreamer(clock), FakeDownloads(), FakePlayback()
    monkeypatch.setattr("bootstrap.container.TorrServer", lambda **_: streamer)
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: downloads
    )
    monkeypatch.setattr("bootstrap.container.JellyfinPlayback", lambda **_: playback)

    def urlopen(request: urllib.request.Request, timeout: float | None = None) -> Any:
        if request.full_url.startswith(WIKIDATA_URL):
            fake: Any = wikidata
        elif request.full_url.startswith(TVMAZE_URL):
            fake = tvmaze
        else:
            fake = jellyfin
        return fake.urlopen(request, timeout)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    catalog.real = JellyfinCatalog(
        base_url=BASE_URL,
        api_key=API_KEY,
        timeout=1,
        wikidata=WikidataRuntimes(base_url=WIKIDATA_URL, timeout=3),
        tvmaze=TvmazeShows(base_url=TVMAZE_URL, timeout=1),
    )
    monkeypatch.setattr("bootstrap.container.build_catalog", lambda *_: catalog)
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
    played = Played(
        id=world.next_id(),
        key=f"{kind}:{title}",
        kind="movie" if kind == "movie" else "season",
        title=title,
        year=2021,
        season=None if kind == "movie" else 1,
        last_episode=None,
        played_at=datetime(2026, 1, 1, 10, 0, tzinfo=UTC),
        work_id=work_id,
    )

    async def add() -> None:
        async with uow() as tx:
            await tx.works.add(
                Work(
                    id=work_id,
                    kind="movie" if kind == "movie" else "tv",
                    title=title,
                    year=2021,
                    tmdb_id=tmdb_id,
                    overview=world.stored_overview,
                )
            )
            await tx.played.add(played)
            await tx.commit()

    portal.call(add)


@given(parsers.parse('збережений опис "{text}"'))
def stored_overview(world: World, text: str) -> None:
    world.stored_overview = text


@given(parsers.parse('на стіні фільм "{title}" з id TMDB {tmdb:d}'))
def movie_on_wall(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    client: TestClient,
    world: World,
    title: str,
    tmdb: int,
) -> None:
    _on_wall(portal, uow, world, title=title, kind="movie", tmdb_id=tmdb)


@given(parsers.parse('на стіні фільм "{title}" без id TMDB'))
def movie_without_tmdb(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    client: TestClient,
    world: World,
    title: str,
) -> None:
    _on_wall(portal, uow, world, title=title, kind="movie", tmdb_id=None)


@given(parsers.parse('на стіні серіал "{title}" з id TMDB {tmdb:d}'))
def series_on_wall(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    client: TestClient,
    world: World,
    title: str,
    tmdb: int,
) -> None:
    _on_wall(portal, uow, world, title=title, kind="tv", tmdb_id=tmdb)


def _jellyfin_work(
    jellyfin: FakeJellyfinSearch, kind: Any, tmdb: int, imdb: str
) -> None:
    jellyfin.works.append(
        CatalogWork(
            kind=kind,
            tmdb_id=tmdb,
            names={"uk": "Назва", "en": "Name"},
            year=2021,
            imdb=imdb,
        )
    )


@given(parsers.parse('Jellyfin знає фільм з id TMDB {tmdb:d} і IMDb "{imdb}"'))
def jellyfin_movie(jellyfin: FakeJellyfinSearch, tmdb: int, imdb: str) -> None:
    _jellyfin_work(jellyfin, "movie", tmdb, imdb)


@given(parsers.parse('Jellyfin знає серіал з id TMDB {tmdb:d} і IMDb "{imdb}"'))
def jellyfin_series(jellyfin: FakeJellyfinSearch, tmdb: int, imdb: str) -> None:
    _jellyfin_work(jellyfin, "tv", tmdb, imdb)


@given(parsers.parse('опис українською в Jellyfin для id TMDB {tmdb:d}: "{text}"'))
def overview_uk(jellyfin: FakeJellyfinSearch, tmdb: int, text: str) -> None:
    next(w for w in jellyfin.works if w.tmdb_id == tmdb).overviews["uk"] = text


@given(parsers.parse('опис англійською в Jellyfin для id TMDB {tmdb:d}: "{text}"'))
def overview_en(jellyfin: FakeJellyfinSearch, tmdb: int, text: str) -> None:
    next(w for w in jellyfin.works if w.tmdb_id == tmdb).overviews["en"] = text


def _names(listing: str) -> list[str]:
    return [part.strip().strip('"') for part in listing.split(",")]


@given(parsers.parse('Wikidata знає жанри фільму "{imdb}": {names}'))
@given(parsers.parse('Wikidata тепер знає жанри фільму "{imdb}": {names}'))
def wikidata_genres(wikidata: FakeWikidata, imdb: str, names: str) -> None:
    wikidata.genres[imdb] = _names(names)


@given(parsers.parse('Wikidata знає тривалість фільму "{imdb}": {minutes:d} хв'))
def wikidata_runtime(wikidata: FakeWikidata, imdb: str, minutes: int) -> None:
    wikidata.minutes[imdb] = minutes


@given(
    parsers.parse('TVmaze знає серіал з IMDb "{imdb}": жанри {names}, сезонів {n:d}')
)
def tvmaze_show(tvmaze: FakeTvmaze, imdb: str, names: str, n: int) -> None:
    tvmaze.shows.append(
        Show(
            id=7,
            imdb=imdb,
            genres=_names(names),
            seasons=dict.fromkeys(range(1, n + 1), 10),
        )
    )


@given("Jellyfin не відповідає")
def jellyfin_down(jellyfin: FakeJellyfinSearch) -> None:
    jellyfin.down = True


@given("TVmaze не відповідає")
def tvmaze_down(tvmaze: FakeTvmaze) -> None:
    tvmaze.down = True


@given("Wikidata не відповідає")
def wikidata_down(wikidata: FakeWikidata) -> None:
    wikidata.silent = True


@given("минуло дві доби")
def two_days(clock: FakeClock) -> None:
    clock.advance(timedelta(days=2))


@given(parsers.parse('відкривають картку "{title}"'))
@when(parsers.parse('відкривають картку "{title}"'))
def open_card(client: TestClient, world: World, title: str) -> None:
    items = client.get("/board/titles").json()["items"]
    found = [i for i in items if i["title"] == title]
    assert len(found) == 1, f"на стіні нема єдиного тайтла «{title}»"
    world.response = client.get(f"/board/titles/{found[0]['id']}")


@given("під час першого відкриття питали Jellyfin і Wikidata")
def first_open_asked(
    world: World, jellyfin: FakeJellyfinSearch, wikidata: FakeWikidata
) -> None:
    world.after_first = (len(jellyfin.asked), len(wikidata.genre_asked))
    assert world.after_first[0] > 0, "Jellyfin не питали"
    assert world.after_first[1] > 0, "Wikidata не питали про жанри"


def _field(world: World, name: str) -> Any:
    body = world.response.json()
    assert name in body, f"у картці нема поля «{name}»"
    return body[name]


@then(parsers.parse("відповідь {status:d}"))
def status_is(world: World, status: int) -> None:
    assert world.response.status_code == status


@then(parsers.parse('тип картки "{kind}"'))
def kind_is(world: World, kind: str) -> None:
    assert _field(world, "kind") == kind


@then(parsers.parse('опис картки "{text}"'))
def overview_is(world: World, text: str) -> None:
    assert _field(world, "overview") == text


@then("опис картки невідомий")
def overview_unknown(world: World) -> None:
    assert _field(world, "overview") is None


@then(parsers.parse("жанри картки: {names}"))
def genres_are(world: World, names: str) -> None:
    assert _field(world, "genres") == _names(names)


@then("жанри картки невідомі")
def genres_unknown(world: World) -> None:
    assert _field(world, "genres") is None


@then(parsers.parse("тривалість картки {minutes:d} хв"))
def runtime_is(world: World, minutes: int) -> None:
    assert _field(world, "runtime_min") == minutes


@then("тривалість картки невідома")
def runtime_unknown(world: World) -> None:
    assert _field(world, "runtime_min") is None


@then(parsers.parse("сезонів у картці {n:d}"))
def seasons_are(world: World, n: int) -> None:
    assert _field(world, "seasons") == n


@then("сезонів у картці невідомо")
def seasons_unknown(world: World) -> None:
    assert _field(world, "seasons") is None


@then(parsers.parse('Wikidata питали про жанри лише за IMDb "{imdb}"'))
def genres_asked_by_imdb(wikidata: FakeWikidata, imdb: str) -> None:
    assert wikidata.genre_asked == [imdb]


@then("Jellyfin не питали")
def jellyfin_not_asked(jellyfin: FakeJellyfinSearch) -> None:
    assert jellyfin.asked == []


@then("Jellyfin і Wikidata не питали знову")
def not_asked_again(
    world: World, jellyfin: FakeJellyfinSearch, wikidata: FakeWikidata
) -> None:
    assert (len(jellyfin.asked), len(wikidata.genre_asked)) == world.after_first


@given(parsers.parse('TVmaze знає серіал {show_id:d} з IMDb "{imdb}"'))
def tvmaze_knows_show(tvmaze: FakeTvmaze, show_id: int, imdb: str) -> None:
    tvmaze.shows.append(Show(id=show_id, imdb=imdb))


@given(
    parsers.parse("у TVmaze серіал {show_id:d} має сезон {season:d} з прем'єрою {day}")
)
def tvmaze_premiere(tvmaze: FakeTvmaze, show_id: int, season: int, day: str) -> None:
    show = next(s for s in tvmaze.shows if s.id == show_id)
    show.seasons[season] = 10
    show.premieres[season] = day


@given(
    parsers.parse("у TVmaze серіал {show_id:d} має сезон {season:d} без дати прем'єри")
)
def tvmaze_no_premiere(tvmaze: FakeTvmaze, show_id: int, season: int) -> None:
    show = next(s for s in tvmaze.shows if s.id == show_id)
    show.seasons[season] = None
    show.premieres[season] = None


@given(parsers.parse("у Jellyfin серіал {tmdb:d} без id IMDb і TVDB"))
def jellyfin_series_without_ids(jellyfin: FakeJellyfinSearch, tmdb: int) -> None:
    next(w for w in jellyfin.works if w.tmdb_id == tmdb).ids = {}


@when(parsers.parse("розкривають серіал {tmdb:d} за справжнім каталогом"))
def expand_series(client: TestClient, world: World, tmdb: int) -> None:
    world.response = client.get("/board/catalog/seasons", params={"tmdb_id": tmdb})


@then(parsers.parse("сезони по порядку: {entries}"))
def seasons_in_order(world: World, entries: str) -> None:
    assert world.response.status_code == 200, world.response.text
    shown = [
        f"{item['season']} ({'без року' if item['year'] is None else item['year']})"
        for item in world.response.json()["items"]
    ]
    assert shown == re.findall(r"\d+ \((?:\d{4}|без року)\)", entries)


@then(parsers.parse("позначка «Ще не вийшов» лише на сезонах: {numbers}"))
def upcoming_only(world: World, numbers: str) -> None:
    upcoming = [i["season"] for i in world.response.json()["items"] if i["upcoming"]]
    assert sorted(upcoming) == [int(n) for n in numbers.split(",")]


@then("серіал без сезону один у відповіді")
def single_series(world: World) -> None:
    items = world.response.json()["items"]
    assert [(i["tmdb_id"], i["kind"], i["season"], i["expandable"]) for i in items] == [
        (44, "tv", None, False)
    ]


@then(parsers.parse('твір "{title}" у довіднику повʼязаний з жанрами: {names}'))
def work_linked_to_genres(
    portal: BlockingPortal, engine: AsyncEngine, title: str, names: str
) -> None:
    assert portal.call(linked_names, engine, title) == sorted(_names(names))


def _about(caplog: pytest.LogCaptureFixture, genre: str) -> list[logging.LogRecord]:
    return [r for r in caplog.records if genre in r.getMessage()]


@then(parsers.parse('в журналі сервера є жанр без основного "{genre}"'))
def unmatched_genre_logged(caplog: pytest.LogCaptureFixture, genre: str) -> None:
    assert _about(caplog, genre), f"у журналі нема жанру «{genre}»"


@then(parsers.parse('в записах журналу про цей жанр нема назви тайтла "{title}"'))
def title_not_logged(caplog: pytest.LogCaptureFixture, title: str) -> None:
    records = _about(caplog, "Film based on a literary work")
    assert records, "у журналі нема жанру"
    assert all(title not in r.getMessage() for r in records)


@then(parsers.parse('в журналі сервера нема жанру без основного "{genre}"'))
def matched_genre_not_logged(caplog: pytest.LogCaptureFixture, genre: str) -> None:
    assert _about(caplog, genre) == []
