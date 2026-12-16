"""Кроки для features/search_*.feature."""

import logging

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.use_cases import ChatPerson, HandleChatClick, HandleChatMessage
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.ports.media import TitleMatch
from application.ports.messenger import Button
from application.search.clicks import SearchClicks
from application.search.run import RunSearch
from application.search.start import SEARCH_JOB, StartSearch
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from domain.releases.chain_profile import load_chain_config
from domain.search.releases import FoundRelease
from domain.viewing.advisor import load_advisor_config
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.messenger import FakeMessenger
from tests.support.search import FakeCatalog, FakeIndex

scenarios(
    "features/search_two_languages.feature",
    "features/search_messages.feature",
    "features/search_failures.feature",
)

GB = 1024**3


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def messenger() -> FakeMessenger:
    return FakeMessenger()


@pytest.fixture
def index() -> FakeIndex:
    return FakeIndex()


@pytest.fixture
def catalog() -> FakeCatalog:
    return FakeCatalog()


@pytest.fixture(autouse=True)
def _capture_logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)


@pytest.fixture
def chat(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    catalog: FakeCatalog,
    queue: PostgresJobQueue,
    ids: SequentialIds,
    clock: FakeClock,
) -> HandleChatMessage:
    return HandleChatMessage(
        start_search=StartSearch(
            catalog=catalog, messenger=messenger, queue=queue, ids=ids, clock=clock
        ),
        uow=uow,
        messenger=messenger,
        access_log=LoggingAccessLog(),
        version="test",
    )


@pytest.fixture
def clicks(
    uow: UnitOfWorkFactory, messenger: FakeMessenger, clock: FakeClock
) -> HandleChatClick:
    return HandleChatClick(
        search_clicks=SearchClicks(uow=uow, messenger=messenger, clock=clock),
        uow=uow,
        messenger=messenger,
        access_log=LoggingAccessLog(),
        version="test",
    )


@pytest.fixture
def run_search(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    index: FakeIndex,
    catalog: FakeCatalog,
    clock: FakeClock,
) -> RunSearch:
    return RunSearch(
        uow=uow,
        index=index,
        catalog=catalog,
        messenger=messenger,
        clock=clock,
        chain=load_chain_config({}),
        advisor=load_advisor_config({}),
        space_bytes=70 * GB,
    )


def _result_text(messenger: FakeMessenger) -> str:
    texts = [change.text for _, change in messenger.edits if change.text]
    assert texts, "результату нема"
    return texts[-1]


def _buttons(messenger: FakeMessenger) -> list[Button]:
    keyboards = [c.buttons for _, c in messenger.edits if c.buttons is not None]
    assert keyboards, "кнопок нема"
    return [button for row in keyboards[-1] for button in row]


def _quoted(values: str) -> list[str]:
    return [value.strip().strip('"') for value in values.split(",")]


@given(parsers.parse('в базі є людина чату "{chat_user_id}"'))
def person(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    ids: SequentialIds,
    chat_user_id: str,
) -> None:
    entry = ProvisionEntry(ChatUserId(chat_user_id), Role.USER)
    portal.call(ProvisionUsers(uow=uow, ids=ids).execute, [entry])


@given(
    parsers.parse(
        'TMDB знає "{title}" мовою "{language}" як "{other}" з постером "{poster}"'
    )
)
def tmdb_knows(
    catalog: FakeCatalog, title: str, language: str, other: str, poster: str
) -> None:
    catalog.matches[title, language] = TitleMatch(
        tmdb_id=1, kind="movie", title=other, poster=poster
    )


@given(parsers.parse("тривалість твору за TMDB {minutes:d} хвилин"))
def runtime(catalog: FakeCatalog, minutes: int) -> None:
    catalog.runtime = minutes


@given("TMDB недоступний")
def tmdb_down(catalog: FakeCatalog) -> None:
    catalog.down = True


@given("Prowlarr недоступний")
def prowlarr_down(index: FakeIndex) -> None:
    index.down = True


@given(parsers.parse('Prowlarr не відповідає на запит "{query}"'))
def prowlarr_fails(index: FakeIndex, query: str) -> None:
    index.failing.add(query)


@given(parsers.parse('Prowlarr за запитом "{query}" віддає роздачі:'))
def prowlarr_releases(index: FakeIndex, query: str, datatable: list[list[str]]) -> None:
    header, *rows = datatable
    index.releases[query] = [
        FoundRelease(
            title=row["назва"],
            indexer=row["трекер"],
            link=row["лінк"],
            seeders=int(row["сіди"]),
            size=int(row.get("ГБ", "10")) * GB,
        )
        for row in (dict(zip(header, values, strict=True)) for values in rows)
    ]


@given(parsers.parse('Prowlarr за запитом "{query}" віддає {count:d} роздач'))
def prowlarr_many(index: FakeIndex, query: str, count: int) -> None:
    index.releases[query] = [
        FoundRelease(
            title=f"Дюна 2021 2160p WEB-DL HDR10+ Ukr v{n}",
            indexer="Toloka",
            link=f"l{n}",
            seeders=1000 - n,
            size=20 * GB,
        )
        for n in range(count)
    ]


@when(parsers.parse('людина "{chat_user_id}" пише в чат "{message}"'))
def writes(
    portal: BlockingPortal, chat: HandleChatMessage, chat_user_id: str, message: str
) -> None:
    portal.call(chat.execute, ChatPerson(chat_user_id), message)


@when(parsers.parse('людина шукає "{message}"'))
def searches(
    portal: BlockingPortal,
    chat: HandleChatMessage,
    run_search: RunSearch,
    queue: PostgresJobQueue,
    message: str,
) -> None:
    portal.call(chat.execute, ChatPerson("1002"), message)
    job = portal.call(queue.claim, "test")
    assert job is not None, "задачі пошуку нема в черзі"
    assert job.kind == SEARCH_JOB
    portal.call(run_search.execute, job.payload)


@when(parsers.parse('людина натискає кнопку "{label}"'))
def clicks_button(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    label: str,
) -> None:
    button = next(b for b in _buttons(messenger) if b.text == label)
    data = {"action": button.action.value, **button.args}
    portal.call(clicks.execute, ChatPerson("1002"), data)


@then(parsers.re(r"Prowlarr спитано про (?P<queries>.+)$"))
def asked(index: FakeIndex, queries: str) -> None:
    assert index.queries == _quoted(queries)


@then(parsers.re(r"у збереженому пошуку роздачі: (?P<links>.+)$"))
def stored(portal: BlockingPortal, engine: AsyncEngine, links: str) -> None:
    async def read() -> list[str]:
        async with engine.connect() as conn:
            rows = await conn.execute(text("SELECT data FROM searches"))
            return [row["link"] for (data,) in rows for row in data["rows"]]

    assert portal.call(read) == _quoted(links)


@then(parsers.parse('результат містить "{fragment}"'))
def result_has(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment in _result_text(messenger)


@then(parsers.parse('результат не містить "{fragment}"'))
def result_has_not(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment not in _result_text(messenger)


@then(parsers.re(r"кнопки результату: (?P<labels>.+)$"))
def result_buttons(messenger: FakeMessenger, labels: str) -> None:
    assert [b.text for b in _buttons(messenger)] == _quoted(labels)


@then(
    parsers.parse(
        'надіслано повідомлення "{title}" з текстом "{body}" і картинкою "{image}"'
    )
)
def sent_with_image(
    messenger: FakeMessenger, title: str, body: str, image: str
) -> None:
    assert [(m.title, m.text, m.image) for m in messenger.sent] == [
        (title, body, image)
    ]


@then(parsers.parse("в черзі {count:d} задача пошуку"))
def queued(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    async def read() -> int:
        async with engine.connect() as conn:
            query = text("SELECT count(*) FROM jobs WHERE kind = 'search'")
            return int((await conn.execute(query)).scalar_one())

    assert portal.call(read) == count


@then("нових повідомлень після «шукаю» нема")
def replaced(messenger: FakeMessenger) -> None:
    assert len(messenger.sent) == 1
    assert [sent.id for sent, _ in messenger.edits] == ["m1"]


@then(parsers.parse("результат разом із заголовком не довший за {limit:d} символів"))
def fits_caption(messenger: FakeMessenger, limit: int) -> None:
    title = [c.title for _, c in messenger.edits if c.title][-1]
    assert len(title) + len(_result_text(messenger)) <= limit


@then(parsers.parse('надіслано повідомлення з заголовком "{title}"'))
def sent_title(messenger: FakeMessenger, title: str) -> None:
    assert messenger.sent[-1].title == title


@then(parsers.parse('жодне повідомлення чи лог не містить "{fragment}"'))
def never_leaks(
    messenger: FakeMessenger, caplog: pytest.LogCaptureFixture, fragment: str
) -> None:
    assert len(messenger.sent) > 1, "кнопка нічого не відповіла"
    shown = [f"{m.title} {m.text} {m.image}" for m in messenger.sent]
    shown += [f"{c.title} {c.text}" for _, c in messenger.edits]
    assert not [s for s in shown if fragment in s]
    own = [r for r in caplog.records if not r.name.startswith("pytest_bdd")]
    assert not [r for r in own if fragment in r.getMessage()]
