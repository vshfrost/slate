"""Кроки для features/telegram_find: запитання «Що шукати?» через процес getUpdates."""

import io
import json
import urllib.request
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.use_cases import ChatPerson
from application.search.check import SEARCH_DELIVER_JOB
from application.search.owned import OwnedLookup
from application.search.start import SEARCH_JOB, StartSearch
from bootstrap.container import build_container
from bootstrap.settings import Settings
from domain.identity.access import ACTION_ROLES, Action
from domain.identity.role import Role
from tests.support.bot_api import FakeBotApi
from tests.support.clock import FakeClock
from tests.support.messenger import FakeMessenger
from tests.support.search import FakeCatalog, FakeIndex
from tests.support.telegram import register_person, telegram_people
from tests.support.torrents import FakeDownloads, FakeStreamer
from tests.support.updates import TOKEN, Bot, click, message

scenarios(
    "features/telegram_find.feature",
    "features/telegram_find_button.feature",
)

_IDS = {
    "1001": "00000000-0000-0000-0000-000000000042",
    "2002": "00000000-0000-0000-0000-000000000043",
}


@pytest.fixture
def bot(
    monkeypatch: pytest.MonkeyPatch, portal: BlockingPortal, database_url: str
) -> Iterator[Bot]:
    api = FakeBotApi(TOKEN)
    monkeypatch.setattr(urllib.request, "urlopen", api.urlopen)
    bot = Bot(portal=portal, database_url=database_url, api=api)
    yield bot
    bot.close()


@given(parsers.parse('людина "{chat_user_id}" з імʼям "{name}" вже є в базі'))
@given(parsers.parse('в базі є ще людина "{chat_user_id}" з імʼям "{name}"'))
def known_person(
    portal: BlockingPortal, engine: AsyncEngine, chat_user_id: str, name: str
) -> None:
    register_person(portal, engine, chat_user_id, _IDS[chat_user_id], name)


def queue_message(
    bot: Bot, sender: int, body: str, *, reply_to: int | None = None
) -> int:
    """Ставить повідомлення в чергу Telegram; повертає його message_id."""
    update_id = 10 + len(bot.api.updates)
    name = {1001: "Оля", 2002: "Іван", 3003: "Нова"}[sender]
    bot.api.updates.append(
        message(update_id, body, sender=sender, first_name=name, reply_to=reply_to)
    )
    return update_id


def questions(bot: Bot) -> list[tuple[int, dict[str, Any]]]:
    return [
        (message_id, body)
        for message_id, body in bot.api.delivered
        if body.get("reply_markup", {}).get("force_reply")
    ]


def question_for(bot: Bot, sender: int) -> int:
    found = [
        message_id
        for message_id, body in questions(bot)
        if f"tg://user?id={sender}" in body["text"]
    ]
    assert found, f"запитання з полем відповіді нема: {bot.sent()}"
    return found[-1]


@given(parsers.parse('людина {sender:d} написала боту "{body}"'))
@when(parsers.parse('людина {sender:d} пише боту "{body}"'))
def writes(bot: Bot, sender: int, body: str) -> None:
    queue_message(bot, sender, body)
    bot.run()


@given(parsers.parse('людина {sender:d} відповіла на запитання "{body}"'))
@when(parsers.parse('людина {sender:d} відповідає на запитання "{body}"'))
def replies_own(bot: Bot, sender: int, body: str) -> None:
    queue_message(bot, sender, body, reply_to=question_for(bot, sender))
    bot.run()


@given("процес перезапустився")
@when("процес перезапустився")
def restarted(bot: Bot) -> None:
    bot.close()
    bot.containers.clear()


@then(
    parsers.parse(
        'бот спитав "{question}" з полем відповіді для людини {sender:d} "{name}"'
    )
)
def asked(bot: Bot, question: str, sender: int, name: str) -> None:
    assert len(questions(bot)) == 1, bot.sent()
    ((_, body),) = questions(bot)
    assert len(bot.sent()) == 1, bot.sent()
    assert body["text"].startswith(f'<a href="tg://user?id={sender}">{name}</a>\n')
    assert body["text"].endswith(f"\n\n{question}")
    assert body["reply_markup"] == {"force_reply": True, "selective": True}
    # Відповідь на повідомлення з командою: так `selective` діє й без згадки.
    assert body["reply_parameters"]["message_id"] == bot.api.updates[-1]["update_id"]


def acknowledgements(bot: Bot, query: str) -> int:
    return sum(body.endswith(f"Зрозумів, шукаю {query}") for body in bot.sent())


@then(parsers.parse('бот підтвердив пошук "{query}"'))
def acknowledged(bot: Bot, query: str) -> None:
    assert acknowledgements(bot, query) == 1, bot.sent()


def search_jobs(portal: BlockingPortal, engine: AsyncEngine) -> int:
    async def count() -> int:
        async with engine.connect() as conn:
            query = text("SELECT count(*) FROM jobs WHERE kind = 'search'")
            return await conn.scalar(query) or 0

    return portal.call(count)


@then(parsers.parse("пошуків у черзі {count:d}"))
def searches_queued(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    assert search_jobs(portal, engine) == count


@given(
    parsers.parse(
        'людина {first:d} і людина {second:d} одночасно написали боту "{body}"'
    )
)
def both_write(bot: Bot, first: int, second: int, body: str) -> None:
    queue_message(bot, first, body)
    queue_message(bot, second, body)
    bot.run()


@when(
    parsers.parse('людина {sender:d} відповідає на запитання людини {asker:d} "{body}"')
)
def replies_to_other(bot: Bot, sender: int, asker: int, body: str) -> None:
    queue_message(bot, sender, body, reply_to=question_for(bot, asker))
    bot.run()


@then("бот нічого не додав після запитання")
def nothing_after_question(bot: Bot) -> None:
    assert len(bot.sent()) == 1, bot.sent()


@then(parsers.parse("в базі людей {count:d}"))
def people(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    assert len(telegram_people(portal, engine)) == count


@when("воркер виконує пошуки")
def run_searches(bot: Bot, portal: BlockingPortal, clock: FakeClock) -> None:
    container = bot.container()
    run_search = replace(
        container.run_search,
        index=FakeIndex(),
        catalog=FakeCatalog(),
        owned=OwnedLookup(streamer=FakeStreamer(clock), downloads=FakeDownloads()),
    )

    async def run() -> None:
        while (job := await container.job_queue.claim("test")) is not None:
            if job.kind == SEARCH_JOB:
                await run_search.execute(job.payload)
            elif job.kind == SEARCH_DELIVER_JOB:
                await container.deliver_search.execute(job.payload)

    portal.call(run)


@then(parsers.parse('людина {sender:d} отримала результат пошуку "{query}"'))
def got_result(bot: Bot, sender: int, query: str) -> None:
    found = [
        body
        for body in bot.sent()
        if body.startswith(f'<a href="tg://user?id={sender}">')
        and f"<b>🔎 {query}</b>" in body
    ]
    assert len(found) == 1, bot.sent()


@then("бот мовчить")
def silent(bot: Bot) -> None:
    assert bot.sent() == []


@when(
    parsers.parse('людина {sender:d} відповідає на останнє повідомлення бота "{body}"')
)
def replies_to_last(bot: Bot, sender: int, body: str) -> None:
    queue_message(bot, sender, body, reply_to=bot.api.delivered[-1][0])
    bot.run()


@then("бот нічого не додав після версії")
def nothing_after_version(bot: Bot) -> None:
    assert len(bot.sent()) == 1, bot.sent()
    assert "slate 1.2.3-test" in bot.sent()[0]


# --- нотатка


@given(parsers.parse('людина {sender:d} додала переглянутий фільм "{title}" {year:d}'))
def watched_film(
    portal: BlockingPortal,
    engine: AsyncEngine,
    sender: int,
    title: str,
    year: int,
) -> None:
    async def insert() -> None:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO played (id, key, kind, title, year, played_at, added_by) "
                    "VALUES (:id, 'film', 'movie', :title, :year, now(), :user)"
                ),
                {
                    "id": "00000000-0000-0000-0000-0000000000aa",
                    "title": title,
                    "year": year,
                    "user": _IDS[str(sender)],
                },
            )

    portal.call(insert)


@given(parsers.parse("людина {sender:d} натиснула «📝» у /watched"))
def presses_note(bot: Bot, sender: int) -> None:
    queue_message(bot, sender, "/watched")
    bot.run()
    rows = bot.api.delivered[-1][1]["reply_markup"]["inline_keyboard"]
    # Клавіатуру список дістає редагуванням.
    edits = bot.api.bodies("editMessageText")
    if edits:
        rows = edits[-1]["reply_markup"]["inline_keyboard"]
    (button,) = [b for row in rows for b in row if b["text"] == "📝 1"]
    update_id = 10 + len(bot.api.updates)
    bot.api.updates.append(click(update_id, button["callback_data"], sender=sender))
    bot.run()


# --- notificator


@pytest.fixture
def notificator() -> FakeMessenger:
    return FakeMessenger()


@when(parsers.parse('людина "{chat_user_id}" пише в notificator "{body}"'))
def writes_to_notificator(
    portal: BlockingPortal,
    database_url: str,
    notificator: FakeMessenger,
    chat_user_id: str,
    body: str,
) -> None:
    """Зібраний застосунок з каналом notificator; підмінено лише відправку."""
    container = build_container(
        Settings(
            database_url=database_url,
            chat_channel="notificator",
            chat_token="chat-token-for-bdd-0001",  # noqa: S106 — тестовий, не секрет
            notificator_url="http://notificator:8781",
            notificator_token="client-token-for-bdd-0002",  # noqa: S106 — тестовий, не секрет
            chat_callback_url="http://app:8000/chat/action",
        )
    )
    use_case = container.handle_chat_message
    handle = replace(
        use_case,
        messenger=notificator,
        start_search=StartSearch(
            messenger=notificator,
            queue=container.job_queue,
            ids=use_case.ids,
            clock=container.clock,
        ),
    )

    async def run() -> None:
        try:
            await handle.execute(ChatPerson(chat_user_id), body)
        finally:
            await container.engine.dispose()

    portal.call(run)


@then(parsers.parse('в notificator надіслано "{body}"'))
def sent_to_notificator(notificator: FakeMessenger, body: str) -> None:
    assert notificator.sent[-1].text == body, notificator.sent


# --- кнопка «🔎 Знайти»

_FIND = "🔎 Знайти"
# Без `selective`: клавіатуру бачать усі учасники групи.
_KEYBOARD = {
    "keyboard": [[{"text": _FIND}]],
    "is_persistent": True,
    "resize_keyboard": True,
}


@given("процес забрав нові оновлення")
@when("процес забирає нові оновлення")
def runs_idle(bot: Bot) -> None:
    bot.run()


@then("останнє повідомлення бота показує кнопку «🔎 Знайти» всім")
def last_has_button(bot: Bot) -> None:
    assert bot.api.delivered, "бот нічого не надіслав"
    body = bot.api.delivered[-1][1]
    assert body.get("reply_markup") == _KEYBOARD, body


@then("кожне повідомлення бота показує кнопку «🔎 Знайти» всім")
def all_have_button(bot: Bot) -> None:
    markups = [body.get("reply_markup") for _, body in bot.api.delivered]
    assert markups == [_KEYBOARD, _KEYBOARD], bot.sent()


@when(
    parsers.parse(
        'notificator отримує від людини "{chat_user_id}" повідомлення '
        '"{first}", "{second}" і "{third}"'
    ),
    target_fixture="notified",
)
def notificator_receives(
    monkeypatch: pytest.MonkeyPatch,
    portal: BlockingPortal,
    database_url: str,
    chat_user_id: str,
    first: str,
    second: str,
    third: str,
) -> list[dict[str, Any]]:
    """Справжній адаптер notificator; підмінено лише HTTP."""
    bodies: list[dict[str, Any]] = []

    def urlopen(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        assert isinstance(request.data, bytes)
        bodies.append(json.loads(request.data))
        return io.BytesIO(b'{"id": "n1"}')

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    container = build_container(
        Settings(
            database_url=database_url,
            chat_channel="notificator",
            chat_token="chat-token-for-bdd-0001",  # noqa: S106 — тестовий, не секрет
            notificator_url="http://notificator:8781",
            notificator_token="client-token-for-bdd-0002",  # noqa: S106 — тестовий, не секрет
            chat_callback_url="http://app:8000/chat/action",
        )
    )

    async def run() -> None:
        try:
            for body in (first, second, third):
                await container.handle_chat_message.execute(
                    ChatPerson(chat_user_id), body
                )
        finally:
            await container.engine.dispose()

    portal.call(run)
    return bodies


@then(
    parsers.parse(
        "notificator прийняв {count:d} повідомлення без кнопки під полем вводу"
    )
)
def notified_without_button(notified: list[dict[str, Any]], count: int) -> None:
    assert len(notified) == count, notified
    assert not [
        body for body in notified if _FIND in json.dumps(body, ensure_ascii=False)
    ]
    assert not [body for body in notified if {"keyboard", "reply_markup"} & set(body)]


# Повідомлення бота з клавіатурою: натискання приходить відповіддю на нього.
_KEYBOARD_MESSAGE = 900


@given(parsers.parse("людина {sender:d} натиснула «🔎 Знайти»"))
@when(parsers.parse("людина {sender:d} натискає «🔎 Знайти»"))
def presses_find(bot: Bot, sender: int) -> None:
    queue_message(bot, sender, _FIND, reply_to=_KEYBOARD_MESSAGE)
    bot.run()


@given(
    parsers.parse(
        "людина {first:d} і людина {second:d} одночасно натиснули «🔎 Знайти»"
    )
)
def both_press(bot: Bot, first: int, second: int) -> None:
    queue_message(bot, first, _FIND, reply_to=_KEYBOARD_MESSAGE)
    queue_message(bot, second, _FIND, reply_to=_KEYBOARD_MESSAGE)
    bot.run()


@then("бот спитав двічі")
def asked_twice(bot: Bot) -> None:
    assert len(questions(bot)) == 2, bot.sent()
    assert len(bot.sent()) == 2, bot.sent()


@given("пошук дозволено лише admin")
def search_for_admins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "application.chat.use_cases.ACTION_ROLES",
        {**ACTION_ROLES, Action.SEARCH: Role.ADMIN},
    )


@then("бот двічі відповів відмовою без запитання")
def refused_twice(bot: Bot) -> None:
    assert len(bot.sent()) == 2, bot.sent()
    assert all(
        body.endswith("\n\nУ тебе немає доступу до цієї дії.") for body in bot.sent()
    ), bot.sent()
    assert questions(bot) == []


@then(parsers.parse('останнє запитання "{question}" для людини {sender:d}'))
def last_question(bot: Bot, question: str, sender: int) -> None:
    body = bot.api.delivered[-1][1]
    assert body["text"].endswith(f"\n\n{question}"), bot.sent()
    assert f"tg://user?id={sender}" in body["text"]


@then("нотатку не записано")
def note_not_written(bot: Bot) -> None:
    assert not [body for body in bot.sent() if "нотатку записано" in body], bot.sent()
