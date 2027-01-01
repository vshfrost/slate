"""Кроки для features/telegram_find: запитання «Що шукати?» через процес getUpdates."""

import urllib.request
from collections.abc import Iterator
from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.ports.media import TitleMatch
from application.search.check import SEARCH_DELIVER_JOB
from application.search.owned import OwnedLookup
from application.search.start import SEARCH_JOB
from bootstrap.worker import job_handlers
from domain.identity.access import ACTION_ROLES, Action
from domain.identity.role import Role
from domain.search.releases import other_language
from tests.support.bot_api import FakeBotApi
from tests.support.clock import FakeClock
from tests.support.search import FakeCatalog, FakeIndex
from tests.support.telegram import register_person, telegram_people
from tests.support.torrents import FakeDownloads, FakeStreamer
from tests.support.updates import (
    KEYBOARD,
    TOKEN,
    Bot,
    click,
    message,
    press_button,
)

scenarios(
    "features/telegram_find.feature",
    "features/telegram_find_button.feature",
    "features/telegram_keyboard_return.feature",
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


@given(parsers.parse("людина {sender:d} вибрала «Шукати за текстом»"))
@when(parsers.parse("людина {sender:d} вибирає «Шукати за текстом»"))
def picks_text_search(bot: Bot, sender: int) -> None:
    # Каталогу в цих сценаріях нема, тож у списку лише кнопка пошуку за текстом.
    press_button(bot, sender, "Шукати за текстом")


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
    # Результат — картка: rich-повідомлення, назва в H3, тег автора першим абзацом.
    cards = [body["rich_message"]["html"] for body in bot.api.bodies("sendRichMessage")]
    found = [
        html
        for html in cards
        if f'<p><a href="tg://user?id={sender}">' in html
        and f"<h3>🔎 {query}</h3>" in html
    ]
    assert len(found) == 1, cards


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


# --- кнопка «🔎 Знайти»

# Напис кнопки: команда, під нею назва. Telegram надсилає його звичайним повідомленням, а не відповіддю.
_FIND = "/find\n🔎 Знайти"
_NOW = "/now\n🍿 Що є"


@given("процес забрав нові оновлення")
@when("процес забирає нові оновлення")
def runs_idle(bot: Bot) -> None:
    bot.run()


@then("останнє повідомлення бота показує кнопки «🔎 Знайти» і «🍿 Що є» всім")
def last_has_button(bot: Bot) -> None:
    assert bot.api.delivered, "бот нічого не надіслав"
    body = bot.api.delivered[-1][1]
    assert body.get("reply_markup") == KEYBOARD, body


@then("кожне повідомлення бота показує кнопки «🔎 Знайти» і «🍿 Що є» всім")
def all_have_button(bot: Bot) -> None:
    markups = [body.get("reply_markup") for _, body in bot.api.delivered]
    assert markups == [KEYBOARD, KEYBOARD], bot.sent()


@given(parsers.parse("людина {sender:d} натиснула «🔎 Знайти»"))
@when(parsers.parse("людина {sender:d} натискає «🔎 Знайти»"))
def presses_find(bot: Bot, sender: int) -> None:
    queue_message(bot, sender, _FIND)
    bot.run()


@when(parsers.parse("людина {sender:d} натискає «🍿 Що є»"))
def presses_now(bot: Bot, sender: int) -> None:
    queue_message(bot, sender, _NOW)
    bot.run()


# Клавіатура з написами без команди могла лишитися в чаті: її натискання приходить відповіддю на повідомлення бота.
_OLD_KEYBOARD_MESSAGE = 900


@when(parsers.parse("людина {sender:d} натискає стару кнопку «🔎 Знайти»"))
def presses_old_find(bot: Bot, sender: int) -> None:
    queue_message(bot, sender, "🔎 Знайти", reply_to=_OLD_KEYBOARD_MESSAGE)
    bot.run()


@when(parsers.parse("людина {sender:d} натискає стару кнопку «🍿 Що є»"))
def presses_old_now(bot: Bot, sender: int) -> None:
    queue_message(bot, sender, "🍿 Що є", reply_to=_OLD_KEYBOARD_MESSAGE)
    bot.run()


@when(
    parsers.parse(
        "людина {sender:d} надсилає текст кнопки «🍿 Що є» з пробілом замість нового рядка"
    )
)
def presses_now_with_space(bot: Bot, sender: int) -> None:
    queue_message(bot, sender, "/now 🍿 Що є")
    bot.run()


@when(
    parsers.parse(
        "людина {sender:d} надсилає текст кнопки «🔎 Знайти» з пробілом замість нового рядка"
    )
)
def presses_find_with_space(bot: Bot, sender: int) -> None:
    queue_message(bot, sender, "/find 🔎 Знайти")
    bot.run()


@given("/now дозволено лише admin")
def now_for_admins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "application.chat.use_cases.ACTION_ROLES",
        {**ACTION_ROLES, Action.NOW: Role.ADMIN},
    )


@then(parsers.parse('останнє повідомлення бота починається з "{start}"'))
def last_starts_with(bot: Bot, start: str) -> None:
    rich = bot.api.bodies("sendRichMessage")
    assert rich, "бот нічого не надіслав rich-повідомленням"
    assert rich[-1]["rich_message"]["html"].startswith(f"<h3>{start}</h3>"), rich


@then(parsers.parse('бот не питав "{question}"'))
def never_asked(bot: Bot, question: str) -> None:
    assert not [body for body in bot.sent() if question in body], bot.sent()


@then("жодне повідомлення бота не прибирає кнопки під полем вводу")
def keyboard_kept(bot: Bot) -> None:
    assert bot.api.delivered, "бот нічого не надіслав"
    for _, body in bot.api.delivered:
        markup = body.get("reply_markup", {})
        assert not {"force_reply", "remove_keyboard"} & set(markup), body


@given(
    parsers.parse(
        "людина {first:d} і людина {second:d} одночасно натиснули «🔎 Знайти»"
    )
)
def both_press(bot: Bot, first: int, second: int) -> None:
    queue_message(bot, first, _FIND)
    queue_message(bot, second, _FIND)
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


# --- «Шукаю в каталозі…» після відповіді на запитання


def _catalog(monkeypatch: pytest.MonkeyPatch) -> FakeCatalog:
    catalog = FakeCatalog()
    monkeypatch.setattr("bootstrap.container.build_catalog", lambda *_: catalog)
    return catalog


@given(parsers.parse('каталог знає фільм "{title}" {year:d}'))
def catalog_knows(monkeypatch: pytest.MonkeyPatch, title: str, year: int) -> None:
    match = TitleMatch(
        tmdb_id=693134, kind="movie", title=title, year=year, imdb_id="tt15239678"
    )
    catalog = _catalog(monkeypatch)
    catalog.options = {(title, other_language(title)): [match]}


@given("каталог не відповідає")
def catalog_down(monkeypatch: pytest.MonkeyPatch) -> None:
    _catalog(monkeypatch).down = True


@given("каталог нічого не знає")
def catalog_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    _catalog(monkeypatch)


def _body_text(body: dict[str, Any]) -> str:
    if "rich_message" in body:
        return str(body["rich_message"]["html"])
    return str(body["text"])


def _after_question(bot: Bot) -> list[dict[str, Any]]:
    asked_id = questions(bot)[-1][0]
    return [body for message_id, body in bot.api.delivered if message_id > asked_id]


@then(
    parsers.parse(
        'після відповіді бот надіслав "{first}" з кнопками, а слідом "{second}"'
    )
)
def searching_then(bot: Bot, first: str, second: str) -> None:
    replies = _after_question(bot)
    assert len(replies) == 2, bot.api.delivered
    assert _body_text(replies[0]).endswith(f"\n\n{first}"), replies
    assert replies[0].get("reply_markup") == KEYBOARD, replies
    assert second in _body_text(replies[1]), replies


@then(parsers.parse('бот надіслав "{text_}" з кнопками'))
def sent_with_buttons(bot: Bot, text_: str) -> None:
    found = [
        body
        for _, body in bot.api.delivered
        if _body_text(body).endswith(f"\n\n{text_}")
    ]
    assert len(found) == 1, bot.sent()
    assert found[0].get("reply_markup") == KEYBOARD, found


def _board_events(portal: BlockingPortal, engine: AsyncEngine, body: str) -> int:
    async def count() -> int:
        async with engine.connect() as conn:
            query = text("SELECT count(*) FROM board_events WHERE text = :body")
            return await conn.scalar(query, {"body": body}) or 0

    return portal.call(count)


@then(parsers.parse('на борді нема повідомлення "{body}"'))
def not_on_board(portal: BlockingPortal, engine: AsyncEngine, body: str) -> None:
    assert _board_events(portal, engine, body) == 0


# --- без відповіді (features/telegram_keyboard_return.feature)


@given("годинник зупинено")
def stopped_clock(monkeypatch: pytest.MonkeyPatch, clock: FakeClock) -> None:
    monkeypatch.setattr("bootstrap.container.SystemClock", lambda: clock)


@given(parsers.parse("минає {seconds:d} с"))
@when(parsers.parse("минає {seconds:d} с"))
def time_passes(
    bot: Bot, portal: BlockingPortal, clock: FakeClock, seconds: int
) -> None:
    """Час минув, і воркер виконав усе, чий час настав, своїми обробниками."""
    clock.advance(timedelta(seconds=seconds))
    container = bot.container()
    handlers = job_handlers(container)

    async def run() -> None:
        while (job := await container.job_queue.claim("test")) is not None:
            await handlers[job.kind](job.payload)

    portal.call(run)


def _silent(bot: Bot) -> list[dict[str, Any]]:
    return [body for _, body in bot.api.delivered if body.get("disable_notification")]


@given("бот надіслав одне тихе повідомлення з кнопками")
@then("бот надіслав одне тихе повідомлення з кнопками")
def one_silent(bot: Bot) -> None:
    found = _silent(bot)
    assert len(found) == 1, bot.sent()
    assert found[0].get("reply_markup") == KEYBOARD, found


@then(parsers.parse("тихих повідомлень {count:d}"))
def silent_count(bot: Bot, count: int) -> None:
    assert len(_silent(bot)) == count, bot.sent()


@then("тихого повідомлення нема на борді")
def silent_not_on_board(bot: Bot, portal: BlockingPortal, engine: AsyncEngine) -> None:
    (body,) = _silent(bot)
    assert _board_events(portal, engine, body["text"].split("\n\n", 1)[1]) == 0


@then(parsers.parse('останнє повідомлення бота каже "{reply}"'))
def last_says(bot: Bot, reply: str) -> None:
    assert bot.sent()[-1].endswith(f"\n\n{reply}"), bot.sent()
