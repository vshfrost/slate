"""Кроки для features/board_waitlist.feature: лист очікування борди через HTTP, спільний із Telegram."""

import socket
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal, cast
from uuid import UUID

import pytest
from pydantic import AnyHttpUrl, SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from application.ports.media import SeasonFacts, TitleMatch, WorkDetails
from application.ports.searches import SearchRecord, SearchRow
from application.ports.viewing import View
from application.ports.waitlist import Auto, AutoState, Offer, WaitEntry
from application.waitlist.fulfil import FulfilWait
from bootstrap.api import container_of, create_app
from bootstrap.container import Container
from bootstrap.settings import Settings
from bootstrap.worker import job_handlers
from domain.identity.access import Action
from domain.identity.ids import UserId
from domain.works.work import Work
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.messenger import FakeMessenger
from tests.support.posters import FakePosters
from tests.support.search import FakeCatalog
from tests.support.search_rows import TOO_SLOW, checked, record
from tests.support.torrents import FakeDownloads, FakeStreamer, info_hash_of

scenarios("features/board_waitlist.feature")

_USER = UserId(UUID(int=1))
_ADDED = datetime(2025, 12, 1, 10, 0, tzinfo=UTC)
POSTER = "https://image.tmdb.org/t/p/w500/inception.jpg"


@dataclass
class World:
    client: TestClient
    container: Container
    clock: FakeClock
    catalog: FakeCatalog
    channel: FakeMessenger
    streamer: FakeStreamer
    response: Any = None
    entries: dict[str, UUID] = field(default_factory=dict)  # назва → id запису листа
    offers: dict[str, UUID] = field(default_factory=dict)  # назва → id пропозиції
    works: dict[str, UUID] = field(default_factory=dict)
    searches: dict[str, UUID] = field(
        default_factory=dict
    )  # назва → id звичайного пошуку
    counter: int = 0
    seen: dict[tuple[str, str], int] = field(
        default_factory=dict
    )  # (людина, запис) → версія, яку вона бачила

    def next_id(self) -> UUID:
        self.counter += 1
        return UUID(int=0xB000 + self.counter)

    def call(self, function: Any) -> Any:
        return self.client.portal.call(function)  # type: ignore[union-attr]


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
    streamer, downloads, channel = FakeStreamer(clock), FakeDownloads(), FakeMessenger()
    monkeypatch.setattr("bootstrap.container.build_catalog", lambda *_: catalog)
    monkeypatch.setattr("bootstrap.container.TorrServer", lambda **_: streamer)
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: downloads
    )
    monkeypatch.setattr("bootstrap.container.HttpPosters", lambda **_: FakePosters())
    monkeypatch.setattr("bootstrap.container.SystemClock", lambda: clock)
    monkeypatch.setattr("bootstrap.container.build_messenger", lambda *_: channel)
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
        yield World(client, container_of(app), clock, catalog, channel, streamer)


def _row(res: str, source: str) -> SearchRow:
    return SearchRow(
        title=f"Matrix.1999.{res}.{source}",
        link=f"http://prowlarr.invalid/{res}.torrent",
        indexer="Toloka",
        size=40 * 1024**3,
        seeders=12,
        res=res,
        source=source,
        hdr="",
        ua=True,
        advice="🟢 стрім",
        info_hash=info_hash_of(f"{res}-{source}"),
    )


def _save(
    world: World,
    title: str,
    *,
    year: int | None,
    season: int | None = None,
    poster: str | None = None,
    offer: Offer | None = None,
    tmdb_id: int | None = None,
    kind: str = "movie",
    key: str | None = None,
) -> None:
    entry_id = world.next_id()

    async def add() -> None:
        async with world.container.unit_of_work() as tx:
            await tx.waitlist.add(
                WaitEntry(
                    id=entry_id,
                    kind="tv" if kind == "tv" else "movie",
                    tmdb_id=tmdb_id or 5000 + len(world.entries),
                    ua=title,
                    en=title,
                    year=year,
                    season=season,
                    added_at=_ADDED.replace(day=1 + len(world.entries)),
                    offer=offer,
                    user_id=_USER,
                    poster=poster,
                )
            )
            await tx.commit()

    world.call(add)
    world.entries[key or title] = entry_id
    if offer is not None:
        world.offers[title] = offer.id


# --- Дано ---


@given(
    parsers.parse(
        'у листі очікування є серіал "{title}" сезон {season:d} з id {tmdb_id:d}'
    )
)
def waiting_series_with_id(world: World, title: str, season: int, tmdb_id: int) -> None:
    _save(
        world,
        title,
        year=2024,
        season=season,
        kind="tv",
        tmdb_id=tmdb_id,
        key=f"{title} сезон {season}",
    )


@given(
    parsers.parse(
        'налаштування: мови "{languages}", найнижча якість "{quality}", екранки "{screeners}"'
    )
)
@when(
    parsers.parse(
        'змінюють налаштування: мови "{languages}", найнижча якість "{quality}", екранки "{screeners}"'
    )
)
def settings_are(world: World, languages: str, quality: str, screeners: str) -> None:
    values = {
        "languages": _words(languages),
        "min_quality": quality,
        "screeners": screeners == "так",
    }
    world.call(lambda: world.container.settings_desk.change(values))


@given(parsers.parse('у листі очікування є "{title}" {year:d} з постером "{poster}"'))
def waiting_with_poster(world: World, title: str, year: int, poster: str) -> None:
    _save(world, title, year=year, poster=poster)


@given(parsers.parse('у листі очікування є серіал "{title}" сезон {season:d}'))
def waiting_series(world: World, title: str, season: int) -> None:
    _save(world, title, year=2024, season=season, kind="tv")


@given(
    parsers.parse(
        'у листі очікування знайдено "{title}" {year:d}: роздача "{res}" "{source}"'
    )
)
def found(world: World, title: str, year: int, res: str, source: str) -> None:
    offer = Offer(id=world.next_id(), rows=(_row(res, source),))
    _save(world, title, year=year, offer=offer, tmdb_id=603)


def _search_record() -> SearchRecord:
    """Видача пошуку: «Українською» 4K ▶️, «Російською» 1080p ▶️, 1080p для скачування (рядок 2)."""
    return record(
        checked(res="2160p", langs="ukr", title="Matrix.1999.2160p.ukr"),
        checked(
            res="1080p", langs="ukr", advice=TOO_SLOW, title="Matrix.1999.1080p.ukr"
        ),
        checked(res="1080p", langs="rus", title="Matrix.1999.1080p.rus"),
        languages=("uk", "ru"),
    )


@given(
    parsers.parse('у листі очікування знайдено "{title}" {year:d} із видачею пошуку')
)
def found_with_search(world: World, title: str, year: int) -> None:
    full = _search_record()
    # Кнопки Telegram — лише перша роздача; видача пошуку повніша.
    offer = Offer(id=world.next_id(), rows=(full.rows[0],), record=full)
    _save(world, title, year=year, offer=offer, tmdb_id=603)


@given(parsers.parse('той самий пошук "{title}" збережено як звичайний'))
def same_search_saved(world: World, title: str) -> None:
    search_id = world.next_id()
    saved = replace(_search_record(), id=search_id, created_at=world.clock.now())

    async def save() -> None:
        async with world.container.unit_of_work() as tx:
            await tx.searches.save(saved)
            await tx.commit()

    world.call(save)
    world.searches[title] = search_id


@given("TorrServer не відповідає")
def torrserver_down(world: World) -> None:
    world.streamer.down = True


@given(
    parsers.parse(
        'у листі очікування знайдено "{title}" {year:d}: роздача "{res}" "{source}" з постером'
    )
)
def found_with_poster(
    world: World, title: str, year: int, res: str, source: str
) -> None:
    offer = Offer(id=world.next_id(), rows=(_row(res, source),))
    _save(world, title, year=year, offer=offer, tmdb_id=603, poster=POSTER)


@given(
    parsers.parse(
        'каталог пропонує "{title}" {year:d} з id {tmdb_id:d} і постером "{poster}"'
    )
)
def catalog_offers(
    world: World, title: str, year: int, tmdb_id: int, poster: str
) -> None:
    world.catalog.options[title, "en-US"] = [
        TitleMatch(tmdb_id=tmdb_id, kind="movie", title=title, poster=poster, year=year)
    ]
    world.catalog.works[tmdb_id] = WorkDetails(ua="", en=title, year=year)


@given(
    parsers.parse(
        'каталог пропонує два схожі твори "{query}": {first_year:d} з id {first_id:d} і {second_year:d} з id {second_id:d}'
    )
)
def catalog_choices(
    world: World,
    query: str,
    first_year: int,
    first_id: int,
    second_year: int,
    second_id: int,
) -> None:
    world.catalog.options[query, "en-US"] = [
        TitleMatch(tmdb_id=first_id, kind="movie", title=query, year=first_year),
        TitleMatch(tmdb_id=second_id, kind="movie", title=query, year=second_year),
    ]


@given(parsers.parse('каталог не знає "{query}"'))
def catalog_unknown(world: World, query: str) -> None:
    world.catalog.options[query, "en-US"] = []


@given("каталог недоступний")
def catalog_down(world: World) -> None:
    world.catalog.down = True


def _add_work(
    world: World, title: str, year: int, tmdb_id: int, *, with_view: bool = True
) -> None:
    work_id = world.next_id()

    async def add() -> None:
        async with world.container.unit_of_work() as tx:
            await tx.works.add(
                Work(id=work_id, kind="movie", title=title, year=year, tmdb_id=tmdb_id)
            )
            if with_view:
                await tx.viewing.add_view(
                    View(
                        id=world.next_id(),
                        user_id=_USER,
                        title=title,
                        quality="1080p",
                        tracker="Toloka",
                        info_hash=info_hash_of(title),
                        watched_at=_ADDED,
                        series=False,
                        work_id=work_id,
                    )
                )
            await tx.commit()

    world.call(add)
    world.works[title] = work_id


@given(parsers.parse('твір "{title}" {year:d} з id TMDB {tmdb_id:d} уже на стіні'))
def work_on_wall(world: World, title: str, year: int, tmdb_id: int) -> None:
    _add_work(world, title, year, tmdb_id)


@given(parsers.parse('у твору "{title}" є копія постера'))
def work_has_poster(world: World, title: str) -> None:
    async def save() -> None:
        async with world.container.unit_of_work() as tx:
            await tx.works.save_poster(world.works[title], b"full", b"small")
            await tx.commit()

    world.call(save)


# --- Коли ---


@given(parsers.parse('остання перевірка "{title}" була "{at}"'))
def last_check(world: World, title: str, at: str) -> None:
    _mark_check(world, title, checked_at=datetime.fromisoformat(at))


@given(parsers.parse('перевірка "{title}" не вдалася: "{reason}"'))
def failed_check(world: World, title: str, reason: str) -> None:
    _mark_check(world, title, check_error=reason)


_AUTO = (
    r'(?P<stage>\w+), (?P<method>\w+), якість "(?P<quality>[^"]*)", '
    r'інших (?P<others>\d+), помилка "(?P<error>[^"]*)"'
)


@given(parsers.re(r'автододавання "(?P<title>[^"]*)": ' + _AUTO))
def auto_state(
    world: World,
    title: str,
    stage: str,
    method: str,
    quality: str,
    others: str,
    error: str,
) -> None:
    auto = Auto(
        state=cast(AutoState, stage),
        method=cast(Literal["stream", "download"], method),
        quality=quality,
        others=int(others),
        error=error,
    )
    _mark_check(world, title, auto=auto)


@then(parsers.re(r'у списку "(?P<title>[^"]*)" на етапі ' + _AUTO))
def listed_auto(
    world: World,
    title: str,
    stage: str,
    method: str,
    quality: str,
    others: str,
    error: str,
) -> None:
    item = _listed(world, title)
    assert item["stage"] == stage
    assert item["auto"] == {
        "method": method,
        "quality": quality,
        "others": int(others),
        "error": error or None,
    }


@then(
    parsers.parse(
        'у списку "{title}" найкраща роздача {n:d} "{quality}" стрімом і ще {others:d}'
    )
)
def listed_offer_with_others(
    world: World, title: str, n: int, quality: str, others: int
) -> None:
    assert _listed(world, title)["offer"] == {
        "n": n,
        "quality": quality,
        "method": "stream",
        "others": others,
    }


@then(parsers.parse('у списку "{title}" найкраща роздача {n:d} "{quality}" стрімом'))
def listed_offer(world: World, title: str, n: int, quality: str) -> None:
    offer = _listed(world, title)["offer"]
    assert (offer["n"], offer["quality"], offer["method"]) == (n, quality, "stream")


@then(parsers.parse('у списку "{title}" нема найкращої роздачі'))
def listed_no_offer(world: World, title: str) -> None:
    assert _listed(world, title)["offer"] is None


@then(parsers.parse('у списку "{title}" на етапі {stage} без автододавання'))
def listed_without_auto(world: World, title: str, stage: str) -> None:
    item = _listed(world, title)
    assert item["stage"] == stage
    assert item["auto"] is None


def _mark_check(world: World, title: str, **changes: Any) -> None:
    async def save() -> None:
        async with world.container.unit_of_work() as tx:
            entry = await tx.waitlist.get(world.entries[title], for_update=True)
            assert entry is not None
            await tx.waitlist.save(replace(entry, **changes))
            await tx.commit()

    world.call(save)


@when(parsers.parse('людина "{who}" тисне «Перевірити зараз» для "{title}"'))
def check_now(world: World, who: str, title: str) -> None:
    world.response = world.client.post(
        f"/board/waitlist/{world.entries[title].hex}/check"
    )


@when(parsers.parse('людина "{who}" тисне «Перевірити зараз» для неіснуючого запису'))
def check_now_missing(world: World, who: str) -> None:
    world.response = world.client.post(f"/board/waitlist/{UUID(int=99).hex}/check")


@when("відкривають лист очікування")
def open_list(world: World) -> None:
    world.response = world.client.get("/board/waitlist")


@when(parsers.parse('питають лист про "{query}"'))
def ask(world: World, query: str) -> None:
    world.response = world.client.get(
        "/board/waitlist/proposal", params={"query": query}
    )


@when(parsers.parse('підтверджують у листі "{query}" твір з id {tmdb_id:d}'))
def confirm(world: World, query: str, tmdb_id: int) -> None:
    world.response = world.client.post(
        "/board/waitlist",
        json={"query": query, "tmdb_id": tmdb_id, "kind": "movie"},
    )


@when(parsers.parse('прибирають "{title}" з листа'))
def remove(world: World, title: str) -> None:
    world.response = world.client.delete(f"/board/waitlist/{world.entries[title].hex}")


@when("прибирають неіснуючий запис листа")
def remove_missing(world: World) -> None:
    world.response = world.client.delete(f"/board/waitlist/{UUID(int=99).hex}")


@when("відкривають стіну")
def open_wall(world: World) -> None:
    world.response = world.client.get("/board/titles")


@when(parsers.parse('відкривають картку "{title}"'))
def open_card(world: World, title: str) -> None:
    wall = world.client.get("/board/titles").json()["items"]
    ids = [i["id"] for i in wall if i["title"] == title]
    assert ids, f"на стіні нема «{title}»"
    card_id = ids[0]
    world.response = world.client.get(f"/board/titles/{card_id}")


@when(parsers.parse('людина відповідає «Ще чекаємо» для "{title}"'))
def keep(world: World, title: str) -> None:
    world.response = world.client.post(
        f"/board/waitlist/{world.entries[title].hex}/keep"
    )


def _press(world: World, title: str, action: str, number: int) -> None:
    world.response = world.client.post(
        f"/board/waitlist/{world.entries[title].hex}/rows/{number}",
        json={"action": action},
    )


@when(parsers.parse('людина тисне «Стрімити» для "{title}"'))
def stream(world: World, title: str) -> None:
    _press(world, title, "stream", 1)


@when(parsers.parse('людина тисне «Скачати» для "{title}"'))
def download(world: World, title: str) -> None:
    _press(world, title, "download", 1)


@when(parsers.parse('людина тисне «Стрімити» для "{title}" роздачу {number:d}'))
def stream_number(world: World, title: str, number: int) -> None:
    _press(world, title, "stream", number)


@when(parsers.parse('людина тисне «Скачати» для "{title}" роздачу {number:d}'))
def download_number(world: World, title: str, number: int) -> None:
    _press(world, title, "download", number)


@when(parsers.parse('воркер виконує задачі "{kind}"'))
def run_jobs(world: World, kind: str) -> None:
    handlers = job_handlers(world.container)

    async def work() -> None:
        queue = PostgresJobQueue(world.container.engine, world.clock, only=(kind,))
        while (job := await queue.claim("test")) is not None:
            await handlers[job.kind](job.payload)
            await queue.complete(job.id, attempt=job.attempts)

    world.call(work)


@when(parsers.parse('роздачу з листа для "{title}" додано'))
def fulfilled(world: World, title: str) -> None:
    """Задача стріму чи скачування вдалася: те, що вона робить із записом листа."""

    async def run() -> None:
        await FulfilWait(uow=world.container.unit_of_work)(
            {"wait_id": world.entries[title].hex}
        )

    world.call(run)


@when(parsers.parse('у Telegram підтверджують «Чекати» на "{title}" з id {tmdb_id:d}'))
def telegram_confirm(world: World, title: str, tmdb_id: int) -> None:
    async def run() -> None:
        await world.container.search_desk.waiting.answer(
            Action.WAIT_ADD,
            {"t": tmdb_id, "k": "movie", "n": title, "u": str(_USER)},
            _USER,
        )

    world.call(run)


@when(parsers.parse('у Telegram тиснуть «Ще чекаємо» для "{title}"'))
def telegram_keep(world: World, title: str) -> None:
    async def run() -> None:
        await world.container.handle_chat_click.wait_clicks.execute(
            Action.WAIT_KEEP,
            {"w": world.entries[title].hex, "o": world.offers[title].hex},
            _USER,
        )

    world.call(run)


@when("у Telegram відкривають /wait")
def telegram_list(world: World) -> None:
    world.channel.sent.clear()

    async def run() -> None:
        await world.container.handle_chat_click.wait_clicks.listing.show()

    world.call(run)


def _words(text: str) -> list[str]:
    return [word.strip() for word in text.split(",") if word.strip()]


def _item_of(world: World, key: str) -> dict[str, Any]:
    """Запис листа, як його зараз віддає борда (за ключем у `world.entries`)."""
    listed = world.client.get("/board/waitlist").json()["items"]
    item: dict[str, Any] = next(
        item for item in listed if item["id"] == world.entries[key].hex
    )
    assert "version" in item, item
    assert "conditions" in item, item
    return item


def _version_of(world: World, key: str) -> int:
    listed = world.client.get("/board/waitlist").json()["items"]
    item = next(item for item in listed if item["id"] == world.entries[key].hex)
    return int(item.get("version", 0))


def _body(item: dict[str, Any], version: int, **changes: Any) -> dict[str, Any]:
    conditions = item["conditions"]
    body = {
        "version": version,
        "resolutions": conditions["resolutions"],
        "ranges": conditions["ranges"],
        "sources": conditions["sources"],
        "languages": conditions["languages"],
        "auto_add": conditions["auto_add"],
    }
    return {**body, **changes}


@when(parsers.parse('людина "{who}" відкриває запис "{title}"'))
def person_opens(world: World, who: str, title: str) -> None:
    world.seen[who, title] = _version_of(world, title)


@when(parsers.parse('людина "{who}" відкриває запис "{title}" сезон {season:d}'))
def person_opens_season(world: World, who: str, title: str, season: int) -> None:
    key = f"{title} сезон {season}"
    world.seen[who, key] = _version_of(world, key)


def _save_conditions(
    world: World,
    who: str,
    key: str,
    resolutions: str,
    ranges: str,
    sources: str,
    languages: str,
    auto_add: str,
) -> None:
    world.response = world.client.put(
        f"/board/waitlist/{world.entries[key].hex}/conditions",
        json={
            "version": world.seen[who, key],
            "resolutions": _words(resolutions),
            "ranges": _words(ranges),
            "sources": _words(sources),
            "languages": _words(languages),
            "auto_add": auto_add == "так",
        },
    )


@when(
    parsers.re(
        r'людина "(?P<who>[^"]*)" зберігає умови "(?P<title>[^"]*)": '
        r'роздільність "(?P<resolutions>[^"]*)", діапазон "(?P<ranges>[^"]*)", '
        r'джерело "(?P<sources>[^"]*)", мови "(?P<languages>[^"]*)", '
        r'автододавання "(?P<auto_add>[^"]*)"'
    )
)
def person_saves(
    world: World,
    who: str,
    title: str,
    resolutions: str,
    ranges: str,
    sources: str,
    languages: str,
    auto_add: str,
) -> None:
    _save_conditions(
        world, who, title, resolutions, ranges, sources, languages, auto_add
    )


@when(parsers.parse('людина "{who}" вибирає сезон {season:d} для "{title}"'))
def person_picks_season_of_movie(
    world: World, who: str, season: int, title: str
) -> None:
    _pick_season(world, who, title, season)


@when(
    parsers.parse(
        'людина "{who}" вибирає сезон {season:d} для "{title}" сезон {current:d}'
    )
)
def person_picks_season(
    world: World, who: str, season: int, title: str, current: int
) -> None:
    _pick_season(world, who, f"{title} сезон {current}", season)


def _pick_season(world: World, who: str, key: str, season: int) -> None:
    item = _item_of(world, key)
    world.response = world.client.put(
        f"/board/waitlist/{world.entries[key].hex}/conditions",
        json=_body(item, world.seen[who, key], season=season),
    )


@when(parsers.parse('людина "{who}" зберігає умови неіснуючого запису'))
def person_saves_missing(world: World, who: str) -> None:
    world.response = world.client.put(
        f"/board/waitlist/{UUID(int=99).hex}/conditions",
        json={
            "version": 0,
            "resolutions": ["4K"],
            "ranges": ["SDR"],
            "sources": ["web-dl"],
            "languages": ["uk"],
            "auto_add": True,
        },
    )


# --- Тоді ---


@then(parsers.parse("відповідь {status:d}"))
def status_is(world: World, status: int) -> None:
    assert world.response.status_code == status, world.response.text


@then(parsers.parse('відповідь 200 зі статусом "{status}"'))
def status_field(world: World, status: str) -> None:
    assert world.response.status_code == 200, world.response.text
    assert world.response.json().get("status") == status, world.response.text


def _list(world: World) -> list[dict[str, Any]]:
    assert world.response.status_code == 200, world.response.text
    items: list[dict[str, Any]] = world.response.json().get("items", [])
    return items


def _listed(world: World, title: str) -> dict[str, Any]:
    found_items = [item for item in _list(world) if item.get("title") == title]
    assert len(found_items) == 1, [item.get("title") for item in _list(world)]
    return found_items[0]


def _quoted(text: str) -> list[str]:
    return [part.strip().strip('"') for part in text.split(",")]


@then(parsers.parse("у списку по порядку: {titles}"))
def list_order(world: World, titles: str) -> None:
    assert [i.get("title") for i in _list(world)] == _quoted(titles)


@then(parsers.parse('у "{title}" рік {year:d} і нема сезону, а додано "{at}"'))
def list_year(world: World, title: str, year: int, at: str) -> None:
    item = _listed(world, title)
    assert item.get("year") == year
    assert item.get("season") is None
    assert item.get("added_at") == at


@then(parsers.parse('у "{title}" сезон {season:d}'))
def list_season(world: World, title: str, season: int) -> None:
    assert _listed(world, title).get("season") == season


@then(parsers.parse('постер "{title}" віддається з адреси листа'))
def list_poster(world: World, title: str) -> None:
    item = _listed(world, title)
    assert item.get("poster") == f"/board/waitlist/{world.entries[title].hex}/poster"
    image = world.client.get(item["poster"])
    assert image.status_code == 200
    assert image.content == f"image:{POSTER}".encode()


def _proposal(world: World) -> dict[str, Any]:
    assert world.response.status_code == 200, world.response.text
    body: dict[str, Any] = world.response.json()
    return body


@then(parsers.parse('пропозиція: підтвердити "{title}" з id {tmdb_id:d}'))
def proposal_confirm(world: World, title: str, tmdb_id: int) -> None:
    body = _proposal(world)
    assert body.get("status") == "confirm", body
    assert (body["work"]["title"], body["work"]["tmdb_id"]) == (title, tmdb_id)


@then(
    parsers.parse('пропозиція: вибрати з варіантів, перший "{title}" з id {tmdb_id:d}')
)
def proposal_choose(world: World, title: str, tmdb_id: int) -> None:
    body = _proposal(world)
    assert body.get("status") == "choose", body
    assert (body["options"][0]["title"], body["options"][0]["tmdb_id"]) == (
        title,
        tmdb_id,
    )


@then(parsers.parse('пропозиція не вдалась зі словами "{text}"'))
def proposal_failed(world: World, text: str) -> None:
    body = _proposal(world)
    assert body.get("status") in ("unknown", "catalog_down"), body
    assert text in body["message"]


def _count(world: World) -> int:
    async def read() -> int:
        async with world.container.unit_of_work() as tx:
            return len(await tx.waitlist.all())

    return int(world.call(read))


@then(parsers.parse('"{title}" має стан "{state}"'))
def entry_state(world: World, title: str, state: str) -> None:
    assert _listed(world, title).get("state") == state


@then(parsers.parse('відповідь 409 з кодом "{code}"'))
def conflict_code(world: World, code: str) -> None:
    assert world.response.status_code == 409, world.response.text
    assert world.response.json()["code"] == code


def _has_conditions(
    world: World,
    item: dict[str, Any],
    resolutions: str,
    ranges: str,
    sources: str,
    languages: str,
    auto_add: str,
) -> None:
    conditions = item.get("conditions")
    assert conditions is not None, item
    assert conditions["resolutions"] == _words(resolutions)
    assert conditions["ranges"] == _words(ranges)
    assert conditions["sources"] == _words(sources)
    assert conditions["languages"] == _words(languages)
    assert conditions["auto_add"] is (auto_add == "так")


_CONDITIONS = (
    r'роздільність "(?P<resolutions>[^"]*)", діапазон "(?P<ranges>[^"]*)", '
    r'джерело "(?P<sources>[^"]*)", мови "(?P<languages>[^"]*)", '
    r'автододавання "(?P<auto_add>[^"]*)"'
)


@then(parsers.re(r'умови "(?P<title>[^"]*)": ' + _CONDITIONS))
def entry_conditions(
    world: World,
    title: str,
    resolutions: str,
    ranges: str,
    sources: str,
    languages: str,
    auto_add: str,
) -> None:
    _has_conditions(
        world, _listed(world, title), resolutions, ranges, sources, languages, auto_add
    )


@then(parsers.re(r'умови "(?P<title>[^"]*)" лишились: ' + _CONDITIONS))
def entry_conditions_unchanged(
    world: World,
    title: str,
    resolutions: str,
    ranges: str,
    sources: str,
    languages: str,
    auto_add: str,
) -> None:
    world.response = world.client.get("/board/waitlist")
    entry_conditions(world, title, resolutions, ranges, sources, languages, auto_add)


@then(parsers.parse('"{title}" просить вибрати мову'))
def needs_language(world: World, title: str) -> None:
    assert _listed(world, title).get("needs_language") is True


@then(parsers.parse('"{title}" не просить вибрати мову'))
def needs_no_language(world: World, title: str) -> None:
    assert _listed(world, title).get("needs_language") is False


@then(parsers.parse('доступні мови: "{languages}"'))
def available_languages(world: World, languages: str) -> None:
    assert world.response.status_code == 200, world.response.text
    assert world.response.json().get("languages") == _words(languages)


@then(parsers.parse('у листі є сезони "{title}": {seasons}'))
def listed_seasons(world: World, title: str, seasons: str) -> None:
    found_seasons = sorted(
        item["season"] for item in _list(world) if item["title"] == title
    )
    assert found_seasons == [int(season) for season in _words(seasons)]


@then("у листі очікування нема записів")
def waitlist_empty(world: World) -> None:
    assert _count(world) == 0


@then("у листі очікування один запис")
def waitlist_one(world: World) -> None:
    assert _count(world) == 1


def _wall(world: World) -> list[dict[str, Any]]:
    assert world.response.status_code == 200, world.response.text
    items: list[dict[str, Any]] = world.response.json()["items"]
    return items


def _on_wall(world: World, title: str) -> dict[str, Any]:
    matching = [i for i in _wall(world) if i["title"] == title]
    assert len(matching) == 1, [i["title"] for i in _wall(world)]
    return matching[0]


def _badges(item: dict[str, Any]) -> set[str]:
    names = {"found": "знайдено", "wishlist": "з листа"}
    return {name for key, name in names.items() if item.get(key) is True}


@then(parsers.parse('на стіні є "{title}" зі значками: {badges}'))
def wall_badges(world: World, title: str, badges: str) -> None:
    assert _badges(_on_wall(world, title)) == {b.strip() for b in badges.split(",")}


@then(parsers.parse('на стіні є "{title}" без значка «з листа»'))
def wall_not_from_list(world: World, title: str) -> None:
    assert "з листа" not in _badges(_on_wall(world, title))
    assert _on_wall(world, title).get("wishlist") is False


@then(parsers.parse('"{title}" має значки: {badges}'))
def has_badges(world: World, title: str, badges: str) -> None:
    assert _badges(_on_wall(world, title)) == {b.strip() for b in badges.split(",")}


@then(parsers.parse('на стіні нема "{title}"'))
def not_on_wall(world: World, title: str) -> None:
    assert title not in [i["title"] for i in _wall(world)]


@then(parsers.parse('на стіні один тайтл "{title}"'))
def one_on_wall(world: World, title: str) -> None:
    assert [i["title"] for i in _wall(world)] == [title]
    assert _on_wall(world, title)["poster"] == f"/works/{world.works[title]}/poster"


@then(parsers.parse('постер "{title}" на стіні віддається з адреси листа'))
def wall_poster(world: World, title: str) -> None:
    expected = f"/board/waitlist/{world.entries[title].hex}/poster"
    assert _on_wall(world, title)["poster"] == expected


@then("у журналі додавань нічого нема")
def journal_empty(world: World) -> None:
    async def read() -> int:
        async with world.container.unit_of_work() as tx:
            return len(await tx.wall.additions())

    assert world.call(read) == 0


@then(parsers.parse('у картці знайдено одну роздачу "{quality}"'))
def card_found(world: World, quality: str) -> None:
    assert world.response.status_code == 200, world.response.text
    card = world.response.json().get("found")
    assert card is not None, world.response.text
    assert [(row["n"], row["quality"]) for row in card["rows"]] == [(1, quality)]
    assert card["id"] in {entry.hex for entry in world.entries.values()}


def _jobs(world: World, kind: str) -> list[dict[str, Any]]:
    async def read() -> list[dict[str, Any]]:
        queue = PostgresJobQueue(world.container.engine, world.clock, only=(kind,))
        found_jobs: list[dict[str, Any]] = []
        claimed = []
        while (job := await queue.claim("peek")) is not None:
            found_jobs.append(dict(job.payload))
            claimed.append(job)
        for job in claimed:
            await queue.requeue(job.id, attempt=job.attempts)
        return found_jobs

    return world.call(read)  # type: ignore[no-any-return]


def _found_search(world: World) -> dict[str, Any]:
    assert world.response.status_code == 200, world.response.text
    card = world.response.json().get("found")
    assert card is not None, world.response.text
    search = card.get("search")
    assert search is not None, f"картка знайденого без видачі пошуку: {card}"
    assert isinstance(search, dict)
    return search


@then(parsers.parse('видача картки збігається з видачею звичайного пошуку "{title}"'))
def card_like_search(world: World, title: str) -> None:
    search = _found_search(world)
    plain = world.client.get(f"/board/searches/{world.searches[title].hex}")
    assert plain.status_code == 200, plain.text
    body = plain.json()
    assert search["groups"] == body["groups"]
    assert search["best_download"] == body["best_download"]
    assert search["notes"] == body["notes"]


@then("у видачі картки дві групи й найкраще для скачування")
def card_groups(world: World) -> None:
    search = _found_search(world)
    assert [g["heading"] for g in search["groups"]] == ["Українською", "Російською"]
    assert search["best_download"]["n"] == 2


@then('у черзі нема задач "stream" і "download"')
def no_orders(world: World) -> None:
    assert _jobs(world, "stream") == []
    assert _jobs(world, "download") == []


@then(parsers.parse('задача "{kind}" бере роздачу "{name}"'))
def job_takes_row(world: World, kind: str, name: str) -> None:
    (payload,) = _jobs(world, kind)

    async def read() -> SearchRecord | None:
        async with world.container.unit_of_work() as tx:
            return await tx.searches.get(UUID(hex=payload["search_id"]))

    saved = world.call(read)
    assert saved is not None
    assert [row.title for row in saved.rows] == [name]


@then(
    parsers.parse(
        'у сповіщеннях є помилка додавання з причиною "{reason}" для картки "{title}"'
    )
)
def failure_notice(world: World, reason: str, title: str) -> None:
    response = world.client.get("/board/notifications")
    assert response.status_code == 200, response.text
    failed = [i for i in response.json()["items"] if i["kind"] == "add_failed"]
    assert len(failed) == 1, response.text
    assert reason in failed[0]["text"], failed[0]
    assert failed[0]["link"] == {
        "kind": "title",
        "id": f"w-{world.entries[title].hex}",
        "season": None,
        "release": None,
    }, failed[0]


@then(parsers.parse('задача "{kind}" знає запис листа "{title}"'))
def job_knows_entry(world: World, kind: str, title: str) -> None:
    payloads = _jobs(world, kind)
    assert [p.get("wait_id") for p in payloads] == [world.entries[title].hex]


@then(parsers.parse('у відповіді Telegram немає "{title}"'))
def telegram_lacks(world: World, title: str) -> None:
    assert world.channel.sent, "список не надіслано"
    assert all(title not in message.text for message in world.channel.sent)


@then(
    parsers.re(
        r'"(?P<title>[^"]*)" не перевіряється, остання перевірка "(?P<at>[^"]*)", '
        r"(?:помилки нема|помилка \"(?P<error>[^\"]*)\")$"
    )
)
def check_shown(world: World, title: str, at: str, error: str | None) -> None:
    check = _listed(world, title).get("check")
    assert check is not None, "у записі листа нема check"
    assert check["state"] == "idle", check
    if at == "нема":
        assert check["last_checked_at"] is None, check
    else:
        assert datetime.fromisoformat(
            check["last_checked_at"]
        ) == datetime.fromisoformat(at), check
    assert check["error"] == error, check


@then(parsers.parse('в черзі одна перевірка листа для "{title}"'))
def one_wait_check(world: World, title: str) -> None:
    mine = [
        job
        for job in _jobs(world, "wait_check")
        if job["wait_id"] == world.entries[title].hex
    ]
    assert len(mine) == 1, mine


# --- Додавання серіалу з сезоном і умовами ---

_CONDITIONS_TEXT = (
    r'роздільність "(?P<resolutions>[^"]*)", діапазон "(?P<ranges>[^"]*)", '
    r'джерело "(?P<sources>[^"]*)", мови "(?P<languages>[^"]*)", '
    r'автододавання "(?P<auto_add>[^"]*)"'
)


@given(
    parsers.re(
        r'каталог пропонує серіал "(?P<title>[^"]*)" з id (?P<tmdb_id>\d+), '
        r"сезони (?P<seasons>[\d, ]+?)(?: і невипущений (?P<unreleased>\d+))?, "
        r"найновіший (?P<newest>\d+)"
    )
)
def catalog_offers_series(
    world: World,
    title: str,
    tmdb_id: str,
    seasons: str,
    unreleased: str | None,
    newest: str,
) -> None:
    found_id = int(tmdb_id)
    world.catalog.options[title, "en-US"] = [
        TitleMatch(tmdb_id=found_id, kind="tv", title=title, year=2024)
    ]
    world.catalog.works[found_id] = WorkDetails(ua="", en=title, year=2024)
    world.catalog.season = int(newest)
    world.catalog.season_dates[found_id] = [
        SeasonFacts(number=int(n), premiere=date(2020 + int(n) % 5, 1, 1))
        for n in _words(seasons)
    ] + (
        []
        if unreleased is None
        else [SeasonFacts(number=int(unreleased), premiere=None)]
    )


@then("у відповіді є id і версія запису")
def response_has_id_and_version(world: World) -> None:
    body = world.response.json()
    assert "id" in body, body
    UUID(body["id"])
    assert isinstance(body["version"], int), body


@then("у відповіді id запису той самий")
def response_same_id(world: World) -> None:
    body = world.response.json()
    assert "id" in body, body
    assert body["id"] == world.entries["запамʼятований"].hex


@then(parsers.re(r"запис у відповіді має умови: " + _CONDITIONS_TEXT))
def response_conditions(
    world: World,
    resolutions: str,
    ranges: str,
    sources: str,
    languages: str,
    auto_add: str,
) -> None:
    assert world.response.status_code == 200, world.response.text
    body = world.response.json()
    assert "id" in body, body
    entry_id = body["id"]
    listed = world.client.get("/board/waitlist").json()["items"]
    item = next(item for item in listed if item["id"] == entry_id)
    _has_conditions(world, item, resolutions, ranges, sources, languages, auto_add)


@then(
    parsers.re(r"запис сезону (?P<season>\d+) у списку має умови: " + _CONDITIONS_TEXT)
)
def season_conditions(
    world: World,
    season: str,
    resolutions: str,
    ranges: str,
    sources: str,
    languages: str,
    auto_add: str,
) -> None:
    item = next(item for item in _list(world) if item["season"] == int(season))
    _has_conditions(world, item, resolutions, ranges, sources, languages, auto_add)


@then(parsers.parse('відповідь 422 про поле "{field_name}"'))
def invalid_field(world: World, field_name: str) -> None:
    assert world.response.status_code == 422, world.response.text
    fields = [error["field"] for error in world.response.json()["field_errors"]]
    assert fields == [field_name], world.response.text


@then(parsers.parse("у листі очікування {count:d} записи"))
def waitlist_count(world: World, count: int) -> None:
    assert _count(world) == count


def _add_series(
    world: World, title: str, tmdb_id: int, extra: dict[str, Any] | None = None
) -> None:
    world.response = world.client.post(
        "/board/waitlist",
        json={"query": title, "tmdb_id": tmdb_id, "kind": "tv", **(extra or {})},
    )


@when(
    parsers.parse('додають у лист серіал "{title}" з id {tmdb_id:d}, сезон {season:d}')
)
def add_series_season(world: World, title: str, tmdb_id: int, season: int) -> None:
    _add_series(world, title, tmdb_id, {"season": season})


@when(parsers.parse('додають у лист серіал "{title}" з id {tmdb_id:d} без сезону'))
def add_series_newest(world: World, title: str, tmdb_id: int) -> None:
    _add_series(world, title, tmdb_id)


@when(
    parsers.re(
        r'додають у лист серіал "(?P<title>[^"]*)" з id (?P<tmdb_id>\d+), '
        r"сезон (?P<season>\d+) і умовами: " + _CONDITIONS_TEXT
    )
)
def add_series_with_conditions(
    world: World,
    title: str,
    tmdb_id: str,
    season: str,
    resolutions: str,
    ranges: str,
    sources: str,
    languages: str,
    auto_add: str,
) -> None:
    _add_series(
        world,
        title,
        int(tmdb_id),
        {
            "season": int(season),
            "conditions": {
                "resolutions": _words(resolutions),
                "ranges": _words(ranges),
                "sources": _words(sources),
                "languages": _words(languages),
                "auto_add": auto_add == "так",
            },
        },
    )


@when("запамʼятовують id запису")
def remember_id(world: World) -> None:
    body = world.response.json()
    assert "id" in body, body
    world.entries["запамʼятований"] = UUID(body["id"])
