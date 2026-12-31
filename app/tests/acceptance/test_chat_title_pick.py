"""Кроки для features/chat_title_pick*.feature: Telegram показує тайтли каталогу кнопками, трекери питають після вибору."""

import re
import socket
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Literal
from uuid import UUID

import pytest
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from starlette.testclient import TestClient

from application.chat.use_cases import ChatPerson
from application.ports.media import SeasonFacts, TitleMatch, WorkDetails
from application.ports.messenger import BlockKind, Button, OutgoingMessage
from application.ports.viewing import View
from application.ports.waitlist import WaitEntry
from application.search.check import SEARCH_CHECK_JOB, SEARCH_DELIVER_JOB
from application.search.start import SEARCH_JOB
from bootstrap.api import container_of, create_app
from bootstrap.container import Container
from bootstrap.settings import Settings
from bootstrap.worker import job_handlers
from domain.search.releases import FoundRelease, other_language
from domain.works.work import Work
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.messenger import FakeMessenger
from tests.support.search import FakeCatalog, FakeIndex
from tests.support.torrents import (
    FakeDownloads,
    FakeProbe,
    FakeStreamer,
    info_hash_of,
)

scenarios(
    "features/chat_title_pick.feature",
    "features/chat_title_pick_failures.feature",
    "features/chat_title_pick_clicks.feature",
    "features/chat_title_table.feature",
    "features/chat_title_seasons.feature",
    "features/chat_title_seasons_pick.feature",
    "features/chat_title_seasons_fallback.feature",
)


GB = 1024**3
SEARCH_KINDS = (SEARCH_JOB, SEARCH_CHECK_JOB, SEARCH_DELIVER_JOB)
BOARD_PATH = "/board/searches"


@dataclass
class World:
    client: TestClient
    container: Container
    clock: FakeClock
    index: FakeIndex
    catalog: FakeCatalog
    channel: FakeMessenger  # зовнішній канал: те, що бачить група Telegram
    ids: dict[str, str] = field(default_factory=dict)  # запит → id пошуку з борди

    def queue(self, *kinds: str) -> PostgresJobQueue:
        return PostgresJobQueue(self.container.engine, self.clock, only=kinds)

    def run_everything(self) -> None:
        """Пошук, перевірки й надсилання результату — доки є що виконувати."""
        handlers = job_handlers(self.container)

        async def work() -> None:
            queue = self.queue(*SEARCH_KINDS)
            while (job := await queue.claim("test")) is not None:
                await handlers[job.kind](job.payload)
                await queue.complete(job.id, attempt=job.attempts)

        for _ in range(3):
            self.client.portal.call(work)  # type: ignore[union-attr]


@pytest.fixture
def index() -> FakeIndex:
    return FakeIndex()


@pytest.fixture
def catalog() -> FakeCatalog:
    return FakeCatalog()


@pytest.fixture
def probe() -> FakeProbe:
    return FakeProbe()


@pytest.fixture
def world(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    clock: FakeClock,
    index: FakeIndex,
    catalog: FakeCatalog,
    probe: FakeProbe,
) -> Iterator[World]:
    # Зовнішні сервіси — фейки: мережі в BDD нема. Зовнішній канал чату — теж фейк.
    channel = FakeMessenger()
    monkeypatch.setattr("bootstrap.container.build_catalog", lambda *_: catalog)
    monkeypatch.setattr(
        "bootstrap.container.TorrServer", lambda **_: FakeStreamer(clock)
    )
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: FakeDownloads()
    )
    monkeypatch.setattr("bootstrap.container.ProwlarrIndex", lambda **_: index)
    monkeypatch.setattr("bootstrap.container.Ffprobe", lambda **_: probe)
    monkeypatch.setattr("bootstrap.container.SystemClock", lambda: clock)
    monkeypatch.setattr("bootstrap.container.build_messenger", lambda *_: channel)
    # Питати вміє лише справжній бот Telegram; фейковий канал питає так само.
    monkeypatch.setattr("bootstrap.container._questioner", lambda messenger: messenger)
    monkeypatch.setattr(socket, "gethostname", lambda: "slate-box")
    settings = Settings(
        environment="test",
        database_url=SecretStr(database_url),
        lan_ip="192.168.1.20",
        chat_channel="telegram",
        telegram_bot_token=SecretStr("123456:bot-token-for-bdd"),
        telegram_chat_id="-1001234567890",
    )
    app = create_app(settings)
    with TestClient(app, base_url="http://192.168.1.20:8000") as client:
        yield World(client, container_of(app), clock, index, catalog, channel)


PEOPLE = {"Оля": "2001", "Ігор": "2002"}
_ITEM = re.compile(
    r'"(?P<name>[^"]+)" (?P<year>\d{4}) (?P<kind>фільм|серіал) з id (?P<id>\d+)'
)
_PICK_ACTION = "title"


@dataclass
class Talk:
    """Що вже бачив чат до останньої дії людини."""

    mark: int = 0
    pressed: dict[str, dict[str, object]] = field(default_factory=dict)


@pytest.fixture
def talk() -> Talk:
    return Talk()


def _person(name: str) -> ChatPerson:
    return ChatPerson(PEOPLE[name], name)


def _data(button: Button) -> dict[str, object]:
    """Дані кнопки такі, як їх віддає адаптер Telegram боту."""
    return {"action": button.action.value, **button.args}


def _buttons(message: OutgoingMessage) -> list[Button]:
    return [button for row in message.buttons for button in row]


def _lists(world: World) -> list[OutgoingMessage]:
    """Повідомлення зі списком тайтлів: кнопки дії вибору тайтла."""
    return [
        message
        for message in world.channel.sent
        if any(b.action.value == _PICK_ACTION for b in _buttons(message))
    ]


def _last_list(world: World) -> OutgoingMessage:
    lists = _lists(world)
    assert lists, [m.text for m in world.channel.sent]
    return lists[-1]


def _tables(world: World) -> list[OutgoingMessage]:
    """Повідомлення зі списком тайтлів у вигляді таблиці Telegram."""
    return [
        message
        for message in world.channel.sent
        if any(b.kind is BlockKind.TABLE for b in message.card or ())
    ]


def _last_table(world: World) -> OutgoingMessage:
    tables = _tables(world)
    assert tables, [(m.title, m.card) for m in world.channel.sent]
    return tables[-1]


def _cells(message: OutgoingMessage) -> list[Button]:
    return [
        button
        for block in message.card or ()
        if block.kind is BlockKind.TABLE
        for button in block.buttons
    ]


def _find_cell(world: World, label: str) -> Button:
    cells = [cell for message in _tables(world) for cell in _cells(message)]
    for cell in reversed(cells):
        if cell.text == label:
            return cell
    raise AssertionError(f"назви «{label}» нема: {[c.text for c in cells]}")


def _find_button(world: World, label: str) -> Button:
    for message in reversed(world.channel.sent):
        for button in _buttons(message):
            if button.text == label:
                return button
    raise AssertionError(
        f"кнопки «{label}» нема: {[b.text for m in world.channel.sent for b in _buttons(m)]}"
    )


def _say(world: World, talk: Talk, name: str, text_: str, **extra: str) -> None:
    talk.mark = len(world.channel.sent)
    world.client.portal.call(  # type: ignore[union-attr]
        lambda: world.container.handle_chat_message.execute(
            _person(name), text_, **extra
        )
    )


def _press(world: World, talk: Talk, name: str, data: dict[str, object]) -> None:
    talk.mark = len(world.channel.sent)
    world.client.portal.call(  # type: ignore[union-attr]
        lambda: world.container.handle_chat_click.execute(_person(name), data)
    )


# --- Дано ---


@given(parsers.re(r"в кабінеті мови пошуку (?P<codes>.+)$"))
def cabinet_languages(world: World, codes: str) -> None:
    languages = [code.strip().strip('"') for code in codes.split(",")]
    world.client.portal.call(  # type: ignore[union-attr]
        world.container.settings_desk.change, {"languages": languages}
    )


@given(parsers.parse('в кабінеті найнижча якість "{quality}"'))
def cabinet_min_quality(world: World, quality: str) -> None:
    world.client.portal.call(  # type: ignore[union-attr]
        world.container.settings_desk.change, {"min_quality": quality}
    )


@given(parsers.parse('Prowlarr за запитом "{query}" віддає роздачі:'))
def prowlarr_releases(index: FakeIndex, query: str, datatable: list[list[str]]) -> None:
    header, *rows = datatable
    index.releases[query] = [
        FoundRelease(
            title=row["назва"],
            indexer=row["трекер"],
            link=row["лінк"],
            info_hash=info_hash_of(row["лінк"]),
            seeders=int(row["сіди"]),
            size=int(row["ГБ"]) * GB,
        )
        for row in (dict(zip(header, values, strict=True)) for values in rows)
    ]


@given(parsers.parse('у файлі роздачі "{link}" мови аудіодоріжок: "{language}"'))
def release_language(probe: FakeProbe, link: str, language: str) -> None:
    probe.audio_languages[info_hash_of(link)] = (language,)


@given("каталог недоступний")
def catalog_down(world: World) -> None:
    world.catalog.down = True


def _offer(catalog_: object, query: str, found: list[TitleMatch]) -> None:
    catalog_.options[query, other_language(query)] = found  # type: ignore[attr-defined]
    for match in found:
        catalog_.titles[match.kind, match.tmdb_id] = match  # type: ignore[attr-defined]
        catalog_.years[match.tmdb_id] = match.year  # type: ignore[attr-defined]


@given(parsers.parse('каталог на "{query}" пропонує: {items}'))
def catalog_offers(world: World, query: str, items: str) -> None:
    found: list[TitleMatch] = []
    for item in _ITEM.finditer(items):
        kind: Literal["movie", "tv"] = "movie" if item["kind"] == "фільм" else "tv"
        found.append(
            TitleMatch(
                tmdb_id=int(item["id"]),
                kind=kind,
                title=item["name"],
                year=int(item["year"]),
                imdb_id=f"tt{item['id']}",
            )
        )
    assert found, "у кроці нема жодного тайтла"
    _offer(world.catalog, query, found)


@given(
    parsers.parse(
        'каталог на "{query}" пропонує "{name}" без року фільм з id {tmdb_id:d}'
    )
)
def catalog_offers_yearless(world: World, query: str, name: str, tmdb_id: int) -> None:
    _offer(
        world.catalog,
        query,
        [
            TitleMatch(
                tmdb_id=tmdb_id,
                kind="movie",
                title=name,
                year=None,
                imdb_id=f"tt{tmdb_id}",
            )
        ],
    )


@given(
    parsers.parse(
        'назви твору за каталогом: українською "{ua}", англійською "{en}", рік {year:d}'
    )
)
def work_names(world: World, ua: str, en: str, year: int) -> None:
    world.catalog.work = WorkDetails(ua=ua, en=en, year=year)


@given(parsers.parse('каталог на "{query}" віддає {count:d} різних тайтлів'))
def catalog_gives_many(world: World, query: str, count: int) -> None:
    _offer(
        world.catalog,
        query,
        [
            TitleMatch(
                tmdb_id=100 + n,
                kind="movie",
                title=f"{query} {n}",
                year=2000 + n,
                imdb_id=f"tt{100 + n}",
            )
            for n in range(1, count + 1)
        ],
    )


@given(parsers.parse('каталог на "{query}" нічого не знає'))
def catalog_knows_nothing(world: World, query: str) -> None:
    world.catalog.options[query, other_language(query)] = []


@given(parsers.parse('твір "{title}" {year:d} з id TMDB {tmdb_id:d} уже на стіні'))
def work_on_wall(world: World, title: str, year: int, tmdb_id: int) -> None:
    async def add() -> None:
        async with world.container.unit_of_work() as tx:
            await tx.works.add(
                Work(
                    id=UUID(int=0xC001),
                    kind="movie",
                    title=title,
                    year=year,
                    tmdb_id=tmdb_id,
                )
            )
            await tx.commit()

    world.client.portal.call(add)  # type: ignore[union-attr]


@given(
    parsers.parse('у листі очікування є фільм "{title}" {year:d} з id TMDB {tmdb_id:d}')
)
def waiting_movie(world: World, title: str, year: int, tmdb_id: int) -> None:
    async def add() -> None:
        author = await world.container.board_author.resolve()
        async with world.container.unit_of_work() as tx:
            await tx.waitlist.add(
                WaitEntry(
                    id=UUID(int=0xC002),
                    kind="movie",
                    tmdb_id=tmdb_id,
                    ua=title,
                    en=title,
                    year=year,
                    season=None,
                    added_at=world.container.clock.now(),
                    user_id=author.id,
                )
            )
            await tx.commit()

    world.client.portal.call(add)  # type: ignore[union-attr]


# --- Коли ---


@when(parsers.parse('"{name}" пише в чат "{message}"'))
def writes(world: World, talk: Talk, name: str, message: str) -> None:
    _say(world, talk, name, message, message_id="m-user")


@when(parsers.parse('"{name}" відповідає на питання «Що шукати?»: "{message}"'))
def answers_question(world: World, talk: Talk, name: str, message: str) -> None:
    assert world.channel.questions, "бот не питав «Що шукати?»"
    _say(world, talk, name, message, reply_to=world.channel.questions[-1])


@when(parsers.parse('"{name}" тисне кнопку "{label}"'))
def presses(world: World, talk: Talk, name: str, label: str) -> None:
    data = _data(_find_button(world, label))
    talk.pressed[label] = data
    _press(world, talk, name, data)


@when(parsers.parse('"{name}" тисне назву "{label}"'))
def presses_title(world: World, talk: Talk, name: str, label: str) -> None:
    data = _data(_find_cell(world, label))
    talk.pressed[label] = data
    _press(world, talk, name, data)


@when(parsers.parse('"{name}" тисне ту саму назву "{label}" ще раз'))
def presses_title_again(world: World, talk: Talk, name: str, label: str) -> None:
    _press(world, talk, name, talk.pressed[label])


@when(
    parsers.parse(
        '"{name}" тисне кнопку зі списку, надісланого до оновлення, на тайтл {tmdb_id:d}'
    )
)
def presses_old_list(world: World, talk: Talk, name: str, tmdb_id: int) -> None:
    # Дані кнопки такі, якими їх зберегла версія slate зі списком кнопок.
    data: dict[str, object] = {
        "action": _PICK_ACTION,
        "pick": "0ld11st",
        "user": str(_last_table(world).mention),
        "at": int(world.clock.now().timestamp()),
        "q": "Дюна",
        "id": tmdb_id,
        "kind": "movie",
    }
    _press(world, talk, name, data)


@when(parsers.parse('"{name}" тисне ту саму кнопку "{label}" ще раз'))
def presses_again(world: World, talk: Talk, name: str, label: str) -> None:
    _press(world, talk, name, talk.pressed[label])


@when(parsers.parse('"{name}" тисне кнопку тайтла зі зіпсованими даними'))
def presses_broken(world: World, talk: Talk, name: str) -> None:
    broken = _data(_last_list(world).buttons[0][0])
    for key in list(broken):
        if key != "action":
            del broken[key]
    _press(world, talk, name, broken)


@when("каталог перестає відповідати")
def catalog_stops(world: World) -> None:
    world.catalog.down = True


@when(parsers.parse("проходить {hours:d} годин"))
def hours_pass(world: World, hours: int) -> None:
    world.clock.advance(timedelta(hours=hours))


@when("воркер виконує всі задачі пошуку")
def run_all(world: World) -> None:
    world.run_everything()


@when(
    parsers.parse(
        'людина запускає пошук "{query}" на борді з тайтлом {tmdb_id:d} ({kind})'
    )
)
def board_titled_started(world: World, query: str, tmdb_id: int, kind: str) -> None:
    response = world.client.post(
        BOARD_PATH,
        json={
            "query": query,
            "tmdb_id": tmdb_id,
            "kind": {"фільм": "movie", "серіал": "tv"}[kind],
        },
    )
    assert response.status_code == 202, response.text
    world.ids[query] = response.json()["id"]


# --- Тоді ---


def _queued(world: World, kind: str) -> list[dict[str, Any]]:
    async def read() -> list[dict[str, Any]]:
        queue = world.queue(kind)
        found: list[dict[str, Any]] = []
        claimed = []
        while (job := await queue.claim("peek")) is not None:
            found.append(dict(job.payload))
            claimed.append(job)
        for job in claimed:
            await queue.requeue(job.id, attempt=job.attempts)
        return found

    return world.client.portal.call(read)  # type: ignore[union-attr]


def _stored_titles(world: World, search_id: UUID) -> list[str]:
    async def read() -> list[str]:
        async with world.container.unit_of_work() as tx:
            record = await tx.searches.get(search_id)
        assert record is not None
        return sorted(row.title for row in record.rows)

    return world.client.portal.call(read)  # type: ignore[union-attr]


@then("Prowlarr ще не питали")
def index_untouched(world: World) -> None:
    assert world.index.queries == []


@then(parsers.re(r"Prowlarr питали лише про (?P<queries>.+)$"))
def index_asked_only(world: World, queries: str) -> None:
    assert world.index.queries == [q.strip().strip('"') for q in queries.split(",")]


@then(parsers.parse('у черзі нема задач "{kind}"'))
def no_jobs(world: World, kind: str) -> None:
    assert _queued(world, kind) == []


@then("у листі очікування один запис")
def waitlist_has_one(world: World) -> None:
    async def read() -> int:
        async with world.container.unit_of_work() as tx:
            return len(await tx.waitlist.all())

    assert world.client.portal.call(read) == 1  # type: ignore[union-attr]


@then("бот не питав, чи це той твір")
def no_question(world: World) -> None:
    assert not [m for m in world.channel.sent if "Це той" in m.text]


@then(parsers.parse('"{name}" бачить кнопки тайтлів: {labels}'))
def sees_buttons(world: World, name: str, labels: str) -> None:
    expected = [part.strip().strip('"') for part in labels.split('", "')]
    shown = [b.text for b in _buttons(_last_list(world))]
    assert shown == expected, shown


@then(parsers.parse('список тайтлів — картка із заголовком "{title}"'))
def list_is_card(world: World, title: str) -> None:
    assert _last_table(world).title == title


@then(parsers.parse('в картці списку є абзац "{text_}"'))
def card_has_paragraph(world: World, text_: str) -> None:
    blocks = _last_table(world).card or ()
    assert text_ in [b.text for b in blocks if b.kind is BlockKind.TEXT]


@then(parsers.parse("таблиця списку має клітинки: {labels}"))
def table_cells(world: World, labels: str) -> None:
    expected = [part.strip().strip('"') for part in labels.split('", "')]
    assert [c.text for c in _cells(_last_table(world))] == expected


@then(parsers.parse("таблиця списку має {count:d} клітинок"))
def table_count(world: World, count: int) -> None:
    assert len(_cells(_last_table(world))) == count


@then("кожна клітинка таблиці — посилання")
def cells_are_links(world: World) -> None:
    cells = _cells(_last_table(world))
    assert cells
    assert all(c.link and not c.primary for c in cells)


@then(parsers.parse('в картці списку нема тексту "{fragment}"'))
def card_lacks_text(world: World, fragment: str) -> None:
    blocks = _last_table(world).card or ()
    assert not [b.text for b in blocks if fragment in b.text]


@then("в картці списку нема кнопок під таблицею")
def card_has_only_the_table(world: World) -> None:
    kinds = [b.kind for b in _last_table(world).card or ()]
    assert BlockKind.BUTTONS not in kinds
    assert kinds[-1] is BlockKind.TABLE


@then(parsers.parse('список тайтлів згадує "{name}"'))
def list_mentions(world: World, name: str) -> None:
    mention = _last_table(world).mention
    assert mention is not None

    async def read() -> str | None:
        async with world.container.unit_of_work() as tx:
            identity = await tx.users.chat_identity(mention)
        return identity[1] if identity else None

    assert world.client.portal.call(read) == name  # type: ignore[union-attr]


@then(parsers.parse('"{name}" бачить {count:d} кнопок тайтлів'))
def sees_count(world: World, name: str, count: int) -> None:
    assert len(_buttons(_last_list(world))) == count


@then(parsers.parse('"{name}" бачить повідомлення "{fragment}"'))
def sees_message(world: World, talk: Talk, name: str, fragment: str) -> None:
    fresh = world.channel.sent[talk.mark :]
    assert any(fragment in f"{m.title} {m.text}" for m in fresh), [
        m.text for m in fresh
    ]


@then(parsers.parse('"{name}" бачить повідомлення "{fragment}" один раз'))
def sees_message_once(world: World, name: str, fragment: str) -> None:
    found = [m for m in world.channel.sent if fragment in f"{m.title} {m.text}"]
    assert len(found) == 1, [m.text for m in world.channel.sent]


@then("кожна кнопка тайтлів має не більше 64 знаків")
def buttons_fit(world: World) -> None:
    for button in _buttons(_last_list(world)):
        assert len(button.text) <= 64, button.text


@then(parsers.parse('перша кнопка тайтлів закінчується на "{ending}"'))
def first_button_ends(world: World, ending: str) -> None:
    assert _buttons(_last_list(world))[0].text.endswith(ending)


@then(parsers.parse('список тайтлів містить повну назву "{name}"'))
def list_has_full_name(world: World, name: str) -> None:
    assert name in _last_list(world).text


@then('у черзі одна задача "search"')
def one_search(world: World) -> None:
    assert len(_queued(world, "search")) == 1


def _search_ids(world: World) -> list[UUID]:
    async def read() -> list[UUID]:
        async with world.container.engine.connect() as conn:
            found = await conn.execute(text("SELECT id FROM searches ORDER BY id"))
            return [row[0] for row in found]

    return world.client.portal.call(read)  # type: ignore[union-attr]


@then(parsers.parse('у пошуку Олі лише роздача "{release}"'))
def only_release(world: World, release: str) -> None:
    ids = _search_ids(world)
    assert len(ids) == 1, ids
    assert _stored_titles(world, ids[0]) == [release]


@then(parsers.parse("у пошуку Олі роздачі: {titles}"))
def stored_releases(world: World, titles: str) -> None:
    ids = _search_ids(world)
    assert len(ids) == 1, ids
    expected = sorted(title.strip().strip('"') for title in titles.split('", "'))
    assert _stored_titles(world, ids[0]) == expected


@then("видача пошуку з борди й з Telegram однакова")
def same_output(world: World) -> None:
    ids = _search_ids(world)
    assert len(ids) == 2, ids
    board, chat = (_stored_titles(world, one) for one in ids)
    assert board == chat == ["Дюна 2021 2160p WEB-DL"]


@then(parsers.parse("у листі очікування є тайтл з id {tmdb_id:d}"))
def waitlist_has(world: World, tmdb_id: int) -> None:
    async def read() -> list[int]:
        async with world.container.unit_of_work() as tx:
            return [entry.tmdb_id for entry in await tx.waitlist.all()]

    assert world.client.portal.call(read) == [tmdb_id]  # type: ignore[union-attr]


# --- Сезони окремими рядками ---

_SEASON_ITEM = re.compile(
    r"(?P<number>\d+) (?:з (?P<date>\d{4}-\d{2}-\d{2}|дати сьогодні)|(?P<none>без дати))"
)
_SEASON_IN_LABEL = re.compile(r"Сезон (\d+)")
_MORE = "Ще сезони"


@given(
    parsers.parse('назви серіалу {tmdb_id:d}: українською "{ua}", англійською "{en}"')
)
def series_names(world: World, tmdb_id: int, ua: str, en: str) -> None:
    world.catalog.works[tmdb_id] = WorkDetails(ua=ua, en=en)


@given(parsers.parse("сезони серіалу {tmdb_id:d} за TVmaze: {items}"))
def series_seasons(world: World, tmdb_id: int, items: str) -> None:
    today = world.clock.now().date()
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


@given(parsers.parse("серіал {tmdb_id:d} має {count:d} сезонів, що вийшли"))
def series_aired(world: World, tmdb_id: int, count: int) -> None:
    # Сезон n вийшов 1 січня 2013 + n року: рік у рядку — 2013 + n.
    world.catalog.season_dates[tmdb_id] = [
        SeasonFacts(number=n, premiere=date(2013 + n, 1, 1))
        for n in range(1, count + 1)
    ]


@given(
    parsers.parse(
        'на стіні серіал "{title}" з id TMDB {tmdb_id:d} і додаванням "{added}"'
    )
)
def series_on_wall(world: World, title: str, tmdb_id: int, added: str) -> None:
    async def add() -> None:
        author = await world.container.board_author.resolve()
        async with world.container.unit_of_work() as tx:
            await tx.works.add(
                Work(
                    id=UUID(int=0xC003),
                    kind="tv",
                    title=title,
                    year=2013,
                    tmdb_id=tmdb_id,
                )
            )
            await tx.viewing.add_view(
                View(
                    id=UUID(int=0xC004),
                    user_id=author.id,
                    title=added,
                    quality="4K",
                    tracker="Toloka",
                    info_hash=f"{0xC004:040x}",
                    watched_at=world.clock.now(),
                    series=True,
                    work_id=UUID(int=0xC003),
                )
            )
            await tx.commit()

    world.client.portal.call(add)  # type: ignore[union-attr]


@given(
    parsers.parse(
        'у листі очікування є серіал "{title}" з id TMDB {tmdb_id:d}, сезон {season:d}'
    )
)
def waiting_season(world: World, title: str, tmdb_id: int, season: int) -> None:
    async def add() -> None:
        author = await world.container.board_author.resolve()
        async with world.container.unit_of_work() as tx:
            await tx.waitlist.add(
                WaitEntry(
                    id=UUID(int=0xC005),
                    kind="tv",
                    tmdb_id=tmdb_id,
                    ua=title,
                    en=title,
                    year=2013,
                    season=season,
                    added_at=world.clock.now(),
                    user_id=author.id,
                )
            )
            await tx.commit()

    world.client.portal.call(add)  # type: ignore[union-attr]


@when("TVmaze перестає відповідати")
def tvmaze_stops(world: World) -> None:
    world.catalog.season_dates.clear()


@when(parsers.parse('"{name}" тисне назву з початкового списку "{label}"'))
def presses_first_list(world: World, talk: Talk, name: str, label: str) -> None:
    first = next(m for m in world.channel.sent if _cells(m))
    cell = next(c for c in _cells(first) if c.text == label)
    _press(world, talk, name, _data(cell))


@when(
    parsers.parse(
        '"{name}" тисне кнопку без сезону зі списку, надісланого до оновлення, на серіал {tmdb_id:d}'
    )
)
def presses_old_series(world: World, talk: Talk, name: str, tmdb_id: int) -> None:
    data: dict[str, object] = {
        "action": _PICK_ACTION,
        "pick": "0ld5er1",
        "user": str(_last_table(world).mention),
        "at": int(world.clock.now().timestamp()),
        "q": "Рік та Морті",
        "id": tmdb_id,
        "kind": "tv",
    }
    _press(world, talk, name, data)


def _under_list(world: World) -> list[str]:
    message = _last_table(world)
    blocks = [b for b in message.card or () if b.kind is BlockKind.BUTTONS]
    return [b.text for block in blocks for b in block.buttons]


@then(parsers.parse('під списком є кнопка "{label}"'))
def under_list_has(world: World, label: str) -> None:
    assert label in _under_list(world), _under_list(world)
    assert label in [b.text for b in _buttons(_last_table(world))]


@then(parsers.parse('під списком нема кнопки "{label}"'))
def under_list_lacks(world: World, label: str) -> None:
    assert label not in _under_list(world), _under_list(world)
    assert label not in [b.text for b in _buttons(_last_table(world))]


@then("серіали TVmaze не питали")
def tvmaze_untouched(world: World) -> None:
    assert world.catalog.seasons_asked == []


def _season_mark(text_: str) -> tuple[int, bool, bool, bool]:
    season = _SEASON_IN_LABEL.search(text_)
    assert season, text_
    return (
        int(season[1]),
        "ще не вийшов" in text_,
        "у колекції" in text_,
        "в очікуванні" in text_,
    )


@then(parsers.parse('сезони списку збігаються з бордою за запитом "{query}"'))
def same_as_board(world: World, query: str) -> None:
    response = world.client.get("/board/catalog", params={"query": query})
    assert response.status_code == 200, response.text
    board = [
        (i["season"], i["upcoming"], i["in_collection"], i["in_waitlist"])
        for i in response.json()["items"]
    ]
    assert board
    bot = [_season_mark(c.text) for c in _cells(_last_table(world))]
    assert bot == board


def _season_job(world: World) -> dict[str, Any]:
    jobs = _queued(world, "search")
    assert len(jobs) == 1, jobs
    return jobs[0]["title"]  # type: ignore[no-any-return]


@then(parsers.parse("пошук у черзі — серіал {tmdb_id:d}, сезон {season:d}"))
def search_for_season(world: World, tmdb_id: int, season: int) -> None:
    assert _season_job(world) == {"tmdb_id": tmdb_id, "kind": "tv", "season": season}


@then(parsers.parse("пошук у черзі — серіал {tmdb_id:d}, усі сезони"))
def search_for_all(world: World, tmdb_id: int) -> None:
    assert _season_job(world) == {"tmdb_id": tmdb_id, "kind": "tv", "season": None}


@then(parsers.parse("у листі очікування є серіал {tmdb_id:d}, сезон {season:d}"))
def waitlist_has_season(world: World, tmdb_id: int, season: int) -> None:
    async def read() -> list[tuple[int, int | None]]:
        async with world.container.unit_of_work() as tx:
            return [(e.tmdb_id, e.season) for e in await tx.waitlist.all()]

    assert world.client.portal.call(read) == [(tmdb_id, season)]  # type: ignore[union-attr]


@then(parsers.parse('"{name}" бачить лише відмову "{fragment}"'))
def sees_only_refusal(world: World, talk: Talk, name: str, fragment: str) -> None:
    """Відмова без нового списку: серед нових повідомлень нема жодного з кнопками чи карткою."""
    fresh = world.channel.sent[talk.mark :]
    assert any(fragment in f"{m.title} {m.text}" for m in fresh), [
        m.text for m in fresh
    ]
    assert not [m for m in fresh if m.buttons or m.card], [m.text for m in fresh]
