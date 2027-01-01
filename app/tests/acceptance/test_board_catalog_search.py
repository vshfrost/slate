"""Кроки для features/board_catalog_search.feature: пошук тайтлів у каталозі через HTTP."""

import re
import socket
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import pytest
from pydantic import AnyHttpUrl, SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from application.ports.media import SeasonFacts, TitleMatch, WorkDetails
from application.ports.viewing import View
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

scenarios(
    "features/board_catalog_search.feature",
    "features/board_catalog_seasons.feature",
    "features/board_catalog_series.feature",
)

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


# --- Сезони окремими тайтлами ---

_SEASON_ITEM = re.compile(
    r"(?P<number>\d+) (?:з (?P<date>\d{4}-\d{2}-\d{2}|дати сьогодні)|(?P<none>без дати))"
)
_ENTRY = re.compile(
    r'"(?P<name>[^"]+)" (?:сезон (?P<season>\d+) \((?P<year>\d{4}|без року)\)|(?P<kind>серіал|фільм))'
)


@given(
    parsers.parse('назви серіалу {tmdb_id:d}: українською "{ua}", англійською "{en}"')
)
def series_names(world: World, tmdb_id: int, ua: str, en: str) -> None:
    world.catalog.works[tmdb_id] = WorkDetails(ua=ua, en=en)


@given(parsers.parse("сезони серіалу {tmdb_id:d} за TVmaze: {items}"))
def series_seasons(world: World, tmdb_id: int, items: str) -> None:
    today = world.container.clock.now().date()
    found = []
    for item in _SEASON_ITEM.finditer(items):
        if item["none"]:
            premiere = None
        elif item["date"] == "дати сьогодні":
            premiere = today
        else:
            premiere = date.fromisoformat(item["date"])
        found.append(SeasonFacts(number=int(item["number"]), premiere=premiere))
    assert found, "у кроці нема жодного сезону"
    world.catalog.season_dates[tmdb_id] = found


@given(
    parsers.parse(
        'каталог знає серіал {tmdb_id:d} "{title}" {year:d} року з постером "{poster}"'
    )
)
def catalog_knows_series(
    world: World, tmdb_id: int, title: str, year: int, poster: str
) -> None:
    world.catalog.titles["tv", tmdb_id] = TitleMatch(
        tmdb_id=tmdb_id, kind="tv", title=title, year=year, poster=poster
    )


@given(
    parsers.parse(
        'каталог на "{query}" віддає серіал "{name}" з id {tmdb_id:d} і {count:d} фільмів "{movie}"'
    )
)
def catalog_gives_series_and_movies(
    world: World, query: str, name: str, tmdb_id: int, count: int, movie: str
) -> None:
    found = [
        TitleMatch(tmdb_id=1000 + n, kind="movie", title=f"{movie} {n}", year=2000 + n)
        for n in range(1, count + 1)
    ]
    found.append(TitleMatch(tmdb_id=tmdb_id, kind="tv", title=name, year=2020))
    world.catalog.options[query, other_language(query)] = found


@given(
    parsers.parse(
        'на стіні серіал "{title}" з id TMDB {tmdb_id:d} і додаванням "{added}"'
    )
)
def series_with_view(world: World, title: str, tmdb_id: int, added: str) -> None:
    work_id = world.next_id()

    async def add() -> None:
        async with world.container.unit_of_work() as tx:
            await tx.works.add(
                Work(id=work_id, kind="tv", title=title, year=2013, tmdb_id=tmdb_id)
            )
            await tx.viewing.add_view(
                View(
                    id=world.next_id(),
                    user_id=_USER,
                    title=added,
                    quality="4K",
                    tracker="Toloka",
                    info_hash=f"{world.counter:040x}",
                    watched_at=world.container.clock.now(),
                    series=True,
                    work_id=work_id,
                )
            )
            await tx.commit()

    world.call(add)


@given(
    parsers.parse(
        'у листі очікування є серіал "{title}" з id TMDB {tmdb_id:d}, сезон {season:d}'
    )
)
def waiting_season(world: World, title: str, tmdb_id: int, season: int) -> None:
    async def add() -> None:
        async with world.container.unit_of_work() as tx:
            await tx.waitlist.add(
                WaitEntry(
                    id=world.next_id(),
                    kind="tv",
                    tmdb_id=tmdb_id,
                    ua=title,
                    en=title,
                    year=2013,
                    season=season,
                    added_at=world.container.clock.now(),
                    user_id=_USER,
                )
            )
            await tx.commit()

    world.call(add)


@when(parsers.parse("розкривають серіал {tmdb_id:d}"))
def expand(world: World, tmdb_id: int) -> None:
    world.response = world.client.get(
        "/board/catalog/seasons", params={"tmdb_id": tmdb_id}
    )


def _shown(item: dict[str, Any]) -> str:
    if item["kind"] == "movie":
        return f'"{item["title"]}" фільм'
    if item["season"] is None:
        return f'"{item["title"]}" серіал'
    year = "без року" if item["year"] is None else item["year"]
    return f'"{item["title"]}" сезон {item["season"]} ({year})'


@then(parsers.parse("по порядку: {entries}"))
def in_order(world: World, entries: str) -> None:
    wanted = [
        f'"{e["name"]}" сезон {e["season"]} ({e["year"]})'
        if e["season"]
        else f'"{e["name"]}" {e["kind"]}'
        for e in _ENTRY.finditer(entries)
    ]
    assert [_shown(item) for item in _items(world)] == wanted


def _seasons(world: World, key: str) -> list[int]:
    return [item["season"] for item in _items(world) if item[key]]


def _listed(numbers: str) -> list[int]:
    return [int(number) for number in numbers.split(",")]


@then(parsers.parse("позначка «Ще не вийшов» лише на сезонах: {numbers}"))
def upcoming_only(world: World, numbers: str) -> None:
    assert sorted(_seasons(world, "upcoming")) == _listed(numbers)


@then("позначки «Ще не вийшов» нема")
def no_upcoming(world: World) -> None:
    assert _seasons(world, "upcoming") == []


@then(parsers.parse("«У колекції» лише на сезонах: {numbers}"))
def collection_only(world: World, numbers: str) -> None:
    assert sorted(_seasons(world, "in_collection")) == _listed(numbers)
    assert not [i for i in _items(world) if i["in_waitlist"]]


@then(parsers.parse("«В очікуванні» лише на сезонах: {numbers}"))
def waiting_only(world: World, numbers: str) -> None:
    assert sorted(_seasons(world, "in_waitlist")) == _listed(numbers)
    assert not [i for i in _items(world) if i["in_collection"]]


@then(parsers.parse('сезони мають постер "{poster}"'))
def seasons_have_poster(world: World, poster: str) -> None:
    seasons = [item for item in _items(world) if item["season"] is not None]
    assert seasons
    assert {item["poster"] for item in seasons} == {poster}


@then(parsers.parse("серіал {tmdb_id:d} можна розкрити"))
def can_expand(world: World, tmdb_id: int) -> None:
    assert _item(world, tmdb_id)["expandable"] is True


@then(parsers.parse("серіал {tmdb_id:d} не можна розкрити"))
def cannot_expand(world: World, tmdb_id: int) -> None:
    assert _item(world, tmdb_id)["expandable"] is False


@then("сезонів серіалів не питали")
def seasons_not_asked(world: World) -> None:
    assert world.catalog.seasons_asked == []


@then(parsers.parse("фільмів у відповіді {count:d}"))
def movies_count(world: World, count: int) -> None:
    assert len([i for i in _items(world) if i["kind"] == "movie"]) == count


@then(parsers.parse("тайтл {tmdb_id:d} у колекції і в листі очікування"))
def in_both(world: World, tmdb_id: int) -> None:
    assert _marks(world, tmdb_id) == (True, True)


# --- group=series ---


@given(parsers.parse("у сезоні {number:d} серіалу {tmdb_id:d} {count:d} серій"))
def season_episodes(world: World, number: int, tmdb_id: int, count: int) -> None:
    world.catalog.season_dates[tmdb_id] = [
        replace(facts, episodes=count) if facts.number == number else facts
        for facts in world.catalog.season_dates[tmdb_id]
    ]


@given("TVmaze не відповідає")
def tvmaze_down(world: World) -> None:
    world.catalog.seasons_down = True


@when(parsers.parse('шукають серіал "{query}"'))
def search_series(world: World, query: str) -> None:
    world.response = world.client.get(
        "/board/catalog", params={"query": query, "group": "series"}
    )


@when("шукають серіал без запиту")
def search_series_without_query(world: World) -> None:
    world.response = world.client.get("/board/catalog", params={"group": "series"})


@when(parsers.parse("розкривають сезони серіалу {tmdb_id:d}"))
def expand_series(world: World, tmdb_id: int) -> None:
    world.response = world.client.get(
        "/board/catalog/seasons", params={"tmdb_id": tmdb_id, "group": "series"}
    )


def _body(world: World) -> dict[str, Any]:
    assert world.response.status_code == 200, world.response.text
    return world.response.json()  # type: ignore[no-any-return]


@then(parsers.parse('заголовок "{title}" без сезону'))
def heading_without_season(world: World, title: str) -> None:
    body = _body(world)
    assert (body.get("title"), body.get("season", "нема")) == (title, None)


@then(parsers.parse('заголовок "{title}" і сезон {season:d}'))
def heading_with_season(world: World, title: str, season: int) -> None:
    body = _body(world)
    assert (body.get("title"), body.get("season")) == (title, season)


@then(
    parsers.parse("серіал {tmdb_id:d} зустрічається один раз і має сезонів {count:d}")
)
def series_once(world: World, tmdb_id: int, count: int) -> None:
    found = [item for item in _items(world) if item["tmdb_id"] == tmdb_id]
    assert [item.get("seasons") for item in found] == [count]
    assert all(item["kind"] == "tv" for item in found)


@then(
    parsers.parse("серіал {tmdb_id:d} зустрічається один раз і без кількості сезонів")
)
def series_once_unknown(world: World, tmdb_id: int) -> None:
    found = [item for item in _items(world) if item["tmdb_id"] == tmdb_id]
    assert [item.get("seasons", "нема") for item in found] == [None]


@then(parsers.parse("тайтл {tmdb_id:d} без кількості сезонів"))
def movie_without_seasons(world: World, tmdb_id: int) -> None:
    assert _item(world, tmdb_id).get("seasons", "нема") is None


@then(parsers.parse('каталог питали про "{title}" без року'))
def asked_without_year(world: World, title: str) -> None:
    assert [(t, y) for t, y, _ in world.catalog.searched] == [(title, None)]


@then(parsers.parse('статус сезонів "{status}"'))
def seasons_status(world: World, status: str) -> None:
    assert _body(world).get("status") == status


@then("сезонів у відповіді нема")
def no_seasons(world: World) -> None:
    assert _items(world) == []


@then(parsers.parse("сезони по порядку: {numbers}"))
def seasons_in_order(world: World, numbers: str) -> None:
    assert [item["season"] for item in _items(world)] == [
        int(n) for n in numbers.split(", ")
    ]


def _season(world: World, number: int) -> dict[str, Any]:
    found = [item for item in _items(world) if item["season"] == number]
    assert found, f"нема сезону {number}: {_items(world)}"
    return found[0]


@then(parsers.parse("у сезоні {number:d} серій {count:d}"))
def season_has_episodes(world: World, number: int, count: int) -> None:
    assert _season(world, number).get("episodes", "нема") == count


@then(parsers.parse("у сезоні {number:d} кількість серій невідома"))
def season_episodes_unknown(world: World, number: int) -> None:
    assert _season(world, number).get("episodes", "нема") is None


@then(parsers.parse("сезон {number:d} позначено «Ще не вийшов»: {answer}"))
def season_upcoming(world: World, number: int, answer: str) -> None:
    assert _season(world, number)["upcoming"] is (answer == "так")


@then(parsers.parse("сезони в колекції: {numbers}"))
def seasons_in_collection(world: World, numbers: str) -> None:
    assert sorted(_seasons(world, "in_collection")) == _listed(numbers)


@then(parsers.parse("сезони в листі очікування: {numbers}"))
def seasons_in_waitlist(world: World, numbers: str) -> None:
    assert sorted(_seasons(world, "in_waitlist")) == _listed(numbers)


@then("у відповіді лише поле items")
def only_items(world: World) -> None:
    assert list(_body(world)) == ["items"]


@then(parsers.parse("сезон {number:d} без поля episodes"))
def season_without_episodes_field(world: World, number: int) -> None:
    assert "episodes" not in _season(world, number)
