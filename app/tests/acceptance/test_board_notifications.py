"""Кроки для features/board_notifications.feature: дзвіночок борди через HTTP, події — з справжніх відповідей slate."""

import socket
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

import pytest
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from application.chat.broadcast import Broadcast
from application.download import replies as download_replies
from application.now import replies as now_replies
from application.ports.messenger import (
    MessageEdit,
    NoticeKind,
    OutgoingMessage,
    Subject,
    SubjectKind,
)
from application.ports.searches import SearchRecord, SearchRow
from application.ports.viewing import View
from application.ports.waitlist import Offer, WaitEntry
from application.remux import replies as remux_replies
from application.stream import replies as stream_replies
from application.waitlist import replies as waitlist_replies
from bootstrap.api import container_of, create_app
from bootstrap.container import Container
from bootstrap.settings import Settings
from domain.identity.ids import UserId
from domain.works.work import Work
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.messenger import FakeMessenger
from tests.support.torrents import GB, FakeDownloads, FakeStreamer, info_hash_of

scenarios("features/board_notifications.feature")

USER = UserId(UUID(int=1))
SEARCH_ID = UUID(int=77)
WORKS = {"Dune": UUID(int=0xD1), "Severance": UUID(int=0xD2)}
VIEW_ID = UUID(int=0xE1)
SERIES_VIEW_ID = UUID(int=0xE2)
SERIES_RELEASE = info_hash_of("Severance-v2")
SERIES_TEXT = "📺 Сезон 2, нові серії 5–6 (тепер 6 з 10)"


@dataclass
class World:
    client: TestClient
    container: Container
    clock: FakeClock
    telegram: FakeMessenger
    broadcast: Broadcast
    response: Any = None
    ids: dict[str, str] = field(default_factory=dict)

    def call(self, function: Any, *args: Any) -> Any:
        return self.client.portal.call(function, *args)  # type: ignore[union-attr]

    def notifications(self) -> dict[str, Any]:
        response = self.client.get("/board/notifications")
        assert response.status_code == 200, response.text
        body: dict[str, Any] = response.json()
        return body


def _world(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    clock: FakeClock,
    *,
    telegram: bool,
) -> Any:
    channel = FakeMessenger()
    monkeypatch.setattr("bootstrap.container.build_catalog", lambda *_: _Catalog())
    monkeypatch.setattr(
        "bootstrap.container.TorrServer", lambda **_: FakeStreamer(clock)
    )
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: FakeDownloads()
    )
    monkeypatch.setattr("bootstrap.container.SystemClock", lambda: clock)
    monkeypatch.setattr(socket, "gethostname", lambda: "slate-box")
    extra: dict[str, Any] = {}
    if telegram:
        monkeypatch.setattr("bootstrap.container.build_messenger", lambda *_: channel)
        extra = {
            "chat_channel": "telegram",
            "telegram_bot_token": SecretStr("123456:bot-token-for-bdd"),
            "telegram_chat_id": "-1001234567890",
        }
    settings = Settings(
        environment="test",
        database_url=SecretStr(database_url),
        lan_ip="192.168.1.20",
        **extra,
    )
    app = create_app(settings)
    client = TestClient(app, base_url="http://192.168.1.20:8000")
    client.__enter__()
    container = container_of(app)
    broadcast = Broadcast(
        uow=container.unit_of_work,
        ids=SequentialIds(start=9000),
        clock=clock,
        delivery=container.delivery,
    )
    return client, World(client, container, clock, channel, broadcast)


class _Catalog:
    """Каталог, до якого ці сценарії не звертаються."""

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"каталог не потрібен: {name}")


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch, database_url: str, clock: FakeClock) -> Any:
    clients: list[TestClient] = []

    def open_board(telegram: bool) -> World:
        client, world = _world(monkeypatch, database_url, clock, telegram=telegram)
        clients.append(client)
        assert isinstance(world, World)
        return world

    yield open_board
    for client in clients:
        client.__exit__(None, None, None)


@given("підключено лише борду", target_fixture="world")
def only_board(opened: Callable[[bool], World]) -> World:
    return opened(False)


@given("підключено борду й Telegram", target_fixture="world")
def board_and_telegram(opened: Callable[[bool], World]) -> World:
    return opened(True)


# --- події ---


def _entry() -> WaitEntry:
    return WaitEntry(
        id=UUID(int=3),
        kind="movie",
        tmdb_id=1,
        ua="Dune",
        en="Dune",
        year=2021,
        season=None,
        added_at=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
    )


def _search() -> SearchRecord:
    row = SearchRow(
        title="Дюна 2021 2160p WEB-DL",
        link="https://tracker.example/1",
        indexer="Toloka",
        size=20 * GB,
        seeders=100,
        res="2160p",
        source="web-dl",
        hdr="SDR",
        ua=True,
        advice="піде стрімом",
        check="ок",
    )
    return SearchRecord(
        id=SEARCH_ID,
        query="дюна",
        created_at=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
        message_id="",
        rows=(row,),
        user_id=USER,
    )


async def _add_works(world: World) -> None:
    async with world.container.unit_of_work() as tx:
        for title, work_id in WORKS.items():
            tmdb = 95396 if title == "Severance" else 438631
            kind: Literal["movie", "tv"] = "tv" if title == "Severance" else "movie"
            await tx.works.add(
                Work(
                    id=work_id,
                    kind=kind,
                    title=title,
                    year=2021,
                    tmdb_id=tmdb,
                    has_poster=title == "Severance",
                )
            )
        await tx.viewing.add_view(
            View(
                id=VIEW_ID,
                user_id=USER,
                title="Dune",
                quality="1080p",
                tracker="Toloka",
                info_hash=info_hash_of("Dune"),
                watched_at=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
                series=False,
                work_id=WORKS["Dune"],
            )
        )
        await tx.commit()


def _series_payload(world: World) -> dict[str, Any]:
    return {
        "title": "📺 Severance · S02",
        "text": SERIES_TEXT,
        "tmdb_id": 95396,
        "season": 2,
        "episodes": [5, 6],
        "release": SERIES_RELEASE,
        "event": UUID(int=0x5E).hex,
    }


async def _happen(world: World, event: str) -> None:
    send = world.broadcast.send
    if event == "готове скачування":
        ready = download_replies.ready("Dune", refreshed=True, mention=None)
        await send(replace(ready, subject=Subject(SubjectKind.RECORD, VIEW_ID.hex)))
    elif event in (
        "знахідка з листа",
        "знахідка з листа, на яку відповіли «Ще чекаємо»",
    ):
        kept = event != "знахідка з листа"
        entry = replace(
            _entry(),
            offer=Offer(id=UUID(int=4), rows=(_search().rows[0],), kept=kept),
        )
        async with world.container.unit_of_work() as tx:
            await tx.waitlist.add(entry)
            await tx.commit()
        await send(waitlist_replies.offer(entry, "o1", ("🎬",), ("Dune 4K",)))
    elif event == "нові серії":
        await world.container.check_series.notify(
            {
                "title": "📺 Severance · S01",
                "text": "нова серія",
                "tmdb_id": 95396,
            }
        )
    elif event == "нові серії 5–6 другого сезону":
        async with world.container.unit_of_work() as tx:
            await tx.viewing.add_view(
                View(
                    id=SERIES_VIEW_ID,
                    user_id=USER,
                    title="Severance",
                    quality="1080p",
                    tracker="Toloka",
                    info_hash=SERIES_RELEASE,
                    watched_at=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
                    series=True,
                    work_id=WORKS["Severance"],
                    season=2,
                )
            )
            await tx.commit()
        await world.container.check_series.notify(_series_payload(world))
    elif event == "ремукс":
        await send(remux_replies.message(remux_replies.DONE_TITLE, "Dune"))
    elif event == "«Виріши за мене»":
        await send(
            OutgoingMessage(
                title="Dune.torrent",
                text="⏳ додаю на стрім …",
                subject=Subject(SubjectKind.SEARCH, SEARCH_ID.hex),
                notice=NoticeKind.DECIDED,
            )
        )
    elif event == "помилка додавання":
        sent = await send(
            replace(
                stream_replies.adding(1),
                subject=Subject(SubjectKind.SEARCH, SEARCH_ID.hex),
            )
        )
        await world.broadcast.edit(
            sent,
            MessageEdit(text="❌ не додано на стрім: …", notice=NoticeKind.ADD_FAILED),
        )
    elif event == "пошук завершився":
        async with world.container.unit_of_work() as tx:
            await tx.searches.save(_search())
            await tx.commit()
        await world.container.deliver_search.execute({"search_id": SEARCH_ID.hex})
    elif event == "додавання":
        await send(stream_replies.adding(1))
    elif event == "видалення":
        await send(
            now_replies.message(
                now_replies.removed("Dune", refreshed=True, torrent_left=False)
            )
        )
    else:
        raise AssertionError(f"невідома подія: {event}")


@when(parsers.parse('відбувається подія "{event}"'))
def happens(world: World, event: str) -> None:
    if not world.ids:
        world.call(_add_works, world)
        world.ids["works"] = "added"
    world.call(_happen, world, event)


@when("минає година")
def hour(world: World) -> None:
    world.clock.advance(timedelta(hours=1))


@when(parsers.parse("минає {days:d} днів"))
@when(parsers.parse("минає {days:d} дні"))
def days_pass(world: World, days: int) -> None:
    world.clock.advance(timedelta(days=days))


@when("відкривають дзвіночок")
def open_bell(world: World) -> None:
    world.response = world.client.post("/board/notifications/read")


@when(parsers.parse('прибирають сповіщення "{title}"'))
def dismiss(world: World, title: str) -> None:
    item = next(i for i in world.notifications()["items"] if i["title"] == title)
    world.response = world.client.delete(f"/board/notifications/{item['id']}")


@when("прибирають невідоме сповіщення")
def dismiss_unknown(world: World) -> None:
    world.response = world.client.delete(f"/board/notifications/{UUID(int=404).hex}")


# --- перевірки ---


@then("сповіщень нема")
def none(world: World) -> None:
    assert world.notifications() == {"unread": 0, "items": []}


@then(
    parsers.parse('у сповіщеннях один запис виду "{kind}" із заголовком "{title}"'),
)
def one(world: World, kind: str, title: str) -> None:
    items = world.notifications()["items"]
    assert [(i["kind"], i["title"]) for i in items] == [(kind, title)]


@then(parsers.re(r"у сповіщеннях (?P<count>\d+) записи?$"))
def count_of(world: World, count: str) -> None:
    assert len(world.notifications()["items"]) == int(count)


@then("у сповіщеннях 2 записи, жодного непрочитаного")
def all_read(world: World) -> None:
    items = world.notifications()["items"]
    assert len(items) == 2
    assert [i["unread"] for i in items] == [False, False]


@then(parsers.parse("непрочитаних сповіщень: {count:d}"))
def unread(world: World, count: int) -> None:
    assert world.notifications()["unread"] == count


@then(parsers.parse('найновіше сповіщення — "{kind}"'))
def newest(world: World, kind: str) -> None:
    expected = {"ремукс": "remux"}[kind]
    assert world.notifications()["items"][0]["kind"] == expected


@then(parsers.parse('непрочитане лише сповіщення "{title}"'))
def only_unread(world: World, title: str) -> None:
    items = world.notifications()["items"]
    assert [i["title"] for i in items if i["unread"]] == [title]


@then(parsers.parse('сповіщення веде на "{target}"'))
def leads(world: World, target: str) -> None:
    (item,) = world.notifications()["items"]
    expected: dict[str, Any] = {
        "нікуди": None,
        "лист": {"kind": "wait", "id": "", "season": None, "release": None},
        "пошук": {
            "kind": "search",
            "id": SEARCH_ID.hex,
            "season": None,
            "release": None,
        },
    }
    if target.startswith("картку знайденого "):
        expected[target] = {
            "kind": "title",
            "id": f"w-{_entry().id.hex}",
            "season": None,
            "release": None,
        }
    if target.startswith("тайтл "):
        expected[target] = {
            "kind": "title",
            "id": str(WORKS[target.split('"')[1]]),
            "season": None,
            "release": None,
        }
    assert item["link"] == expected[target]


@then(parsers.parse("Telegram отримав сповіщень: {count:d}"))
def telegram_got(world: World, count: int) -> None:
    assert len(world.telegram.sent) == count


@then(parsers.parse("відповідь {status:d}"))
def status(world: World, status: int) -> None:
    assert world.response.status_code == status


def _series_item(world: World) -> dict[str, Any]:
    (item,) = world.notifications()["items"]
    assert item["kind"] == "episodes"
    return item  # type: ignore[no-any-return]


@when("версію нових серій прибрано")
def release_removed(world: World) -> None:
    async def retire() -> None:
        async with world.container.unit_of_work() as tx:
            await tx.viewing.replace_streams([SERIES_RELEASE], at=world.clock.now())
            await tx.commit()

    world.call(retire)


@when("задачу про ті самі нові серії виконано повторно")
def notify_again(world: World) -> None:
    world.call(world.container.check_series.notify, _series_payload(world))


@then("сповіщення про нові серії має сезон 2, серії 5 і 6, постер і ціль із версією")
def series_fields(world: World) -> None:
    item = _series_item(world)
    work = str(WORKS["Severance"])
    assert {k: item.get(k) for k in ("season", "episodes", "poster")} == {
        "season": 2,
        "episodes": [5, 6],
        "poster": f"/works/{work}/poster?size=small",
    }
    assert item["link"] == {
        "kind": "title",
        "id": work,
        "season": 2,
        "release": SERIES_RELEASE,
    }


@then("сповіщення про нові серії веде на сезон 2 без версії")
def series_without_release(world: World) -> None:
    item = _series_item(world)
    assert item["link"] == {
        "kind": "title",
        "id": str(WORKS["Severance"]),
        "season": 2,
        "release": None,
    }


@then("сповіщення не має даних про серії")
def no_series_data(world: World) -> None:
    item = _series_item(world)
    assert {k: item.get(k) for k in ("season", "episodes", "poster")} == {
        "season": None,
        "episodes": [],
        "poster": None,
    }
    assert item["link"].get("season") is None
    assert item["link"].get("release") is None


@then(parsers.parse('текст сповіщення — "{text}"'))
def notice_text(world: World, text: str) -> None:
    assert world.notifications()["items"][0]["text"] == text


@then(parsers.parse('Telegram отримав текст "{text}"'))
def telegram_text(world: World, text: str) -> None:
    assert [m.text for m in world.telegram.sent] == [text]
