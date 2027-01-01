"""Кроки для features/telegram_note: нотатка відповіддю на запитання бота через getUpdates."""

import urllib.request
from collections.abc import Iterator
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.support.bot_api import FakeBotApi
from tests.support.telegram import register_person
from tests.support.title_notes import read_text
from tests.support.updates import (
    KEYBOARD,
    TOKEN,
    Bot,
    click,
    message,
    press_button,
)

scenarios("features/telegram_note.feature")

_PEOPLE = {
    1001: ("00000000-0000-0000-0000-000000000042", "Оля"),
    2002: ("00000000-0000-0000-0000-000000000043", "Іван"),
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


def execute(
    portal: BlockingPortal, engine: AsyncEngine, query: str, **params: object
) -> None:
    async def run() -> None:
        async with engine.begin() as conn:
            await conn.execute(text(query), params)

    portal.call(run)


@given(parsers.parse('людина "{chat_user_id}" з імʼям "{name}" вже є в базі'))
@given(parsers.parse('в базі є ще людина "{chat_user_id}" з імʼям "{name}"'))
def known_person(
    portal: BlockingPortal, engine: AsyncEngine, chat_user_id: str, name: str
) -> None:
    user_id, _ = _PEOPLE[int(chat_user_id)]
    register_person(portal, engine, chat_user_id, user_id, name)


@given(
    parsers.parse(
        'людина {sender:d} додала й переглянула фільми "{first}" і "{second}"'
    )
)
def watched_films(
    portal: BlockingPortal, engine: AsyncEngine, sender: int, first: str, second: str
) -> None:
    for number, title in enumerate((first, second), 1):
        execute(
            portal,
            engine,
            "INSERT INTO played (id, key, kind, title, year, played_at, added_by) "
            "VALUES (:id, :key, 'movie', :title, 2021, "
            "now() - make_interval(hours => :ago), :user)",
            id=f"00000000-0000-0000-0000-0000000000a{number}",
            key=f"film|{title}",
            title=title,
            ago=number,
            user=_PEOPLE[sender][0],
        )


def writes_message(
    bot: Bot, sender: int, body: str, *, reply_to: int | None = None
) -> None:
    update_id = 10 + len(bot.api.updates)
    bot.api.updates.append(
        message(
            update_id,
            body,
            sender=sender,
            first_name=_PEOPLE[sender][1],
            reply_to=reply_to,
        )
    )
    bot.run()


@given(parsers.parse('людина {sender:d} натиснула «📝» біля "{title}"'))
@when(parsers.parse('людина {sender:d} тисне «📝» біля "{title}"'))
def presses_note(bot: Bot, sender: int, title: str) -> None:
    writes_message(bot, sender, "/watched")
    listing = bot.api.delivered[-1][1]
    lines = listing["text"].splitlines()
    (number,) = [line.split(".")[0] for line in lines if f". {title} (" in line]
    rows = listing["reply_markup"]["inline_keyboard"]
    # Клавіатуру список дістає редагуванням.
    edits = bot.api.bodies("editMessageText")
    if edits:
        rows = edits[-1]["reply_markup"]["inline_keyboard"]
    (button,) = [b for row in rows for b in row if b["text"] == f"📝 {number}"]
    update_id = 10 + len(bot.api.updates)
    bot.api.updates.append(
        click(
            update_id,
            button["callback_data"],
            sender=sender,
            first_name=_PEOPLE[sender][1],
        )
    )
    bot.run()


def questions(bot: Bot) -> list[tuple[int, dict[str, Any]]]:
    return [
        (message_id, body)
        for message_id, body in bot.api.delivered
        if body.get("reply_markup", {}).get("force_reply")
    ]


def question_about(bot: Bot, title: str) -> int:
    found = [message_id for message_id, body in questions(bot) if title in body["text"]]
    assert found, f"запитання про «{title}» з полем відповіді нема: {bot.sent()}"
    return found[-1]


@when(parsers.parse('людина {sender:d} відповідає на запитання про "{title}" "{body}"'))
def replies(bot: Bot, sender: int, title: str, body: str) -> None:
    writes_message(bot, sender, body, reply_to=question_about(bot, title))


@given(parsers.parse('людина {sender:d} написала боту "{body}"'))
@when(parsers.parse('людина {sender:d} пише боту "{body}"'))
def writes(bot: Bot, sender: int, body: str) -> None:
    writes_message(bot, sender, body)


@when(parsers.parse('людина {sender:d} відповідає на запитання "{question}" "{body}"'))
def replies_to_question(bot: Bot, sender: int, question: str, body: str) -> None:
    writes_message(bot, sender, body, reply_to=question_about(bot, question))


@then("бот нічого не додав після запитання")
def nothing_after_question(bot: Bot) -> None:
    assert len(questions(bot)) == 1, bot.sent()
    assert bot.api.delivered[-1][0] == questions(bot)[0][0], bot.sent()


@when(parsers.parse("людина {sender:d} вибирає «Шукати за текстом»"))
def picks_text_search(bot: Bot, sender: int) -> None:
    # Каталогу в цих сценаріях нема, тож у списку лише кнопка пошуку за текстом.
    press_button(bot, sender, "Шукати за текстом")


@given("процес перезапустився")
def restarted(bot: Bot) -> None:
    bot.close()
    bot.containers.clear()


@given(parsers.parse('запис "{title}" видалено з історії'))
def deleted(portal: BlockingPortal, engine: AsyncEngine, title: str) -> None:
    execute(portal, engine, "DELETE FROM played WHERE title = :title", title=title)


@then(
    parsers.parse(
        'бот спитав нотатку до "{title}" з полем відповіді для людини {sender:d} "{name}"'
    )
)
def asked(bot: Bot, title: str, sender: int, name: str) -> None:
    assert len(questions(bot)) == 1, bot.sent()
    ((_, body),) = questions(bot)
    assert body["text"].startswith(f'<a href="tg://user?id={sender}">{name}</a>\n')
    assert body["text"].endswith(f"\n\nНапиши нотатку до «{title}» відповіддю.")
    assert body["reply_markup"] == {"force_reply": True, "selective": True}
    assert "reply_parameters" not in body


@then(parsers.parse('бот відповів "{reply}"'))
def replied(bot: Bot, reply: str) -> None:
    assert bot.sent()[-1].endswith(f"\n\n{reply}"), bot.sent()


@then("останнє повідомлення бота показує кнопки «🔎 Знайти» і «🍿 Що є» всім")
def last_has_buttons(bot: Bot) -> None:
    body = bot.api.delivered[-1][1]
    assert body.get("reply_markup") == KEYBOARD, body


@then(parsers.re(r'нотатка фільму "(?P<title>[^"]+)" — "(?P<note>[^"]*)"$'))
def note_is(portal: BlockingPortal, engine: AsyncEngine, title: str, note: str) -> None:
    assert read_text(portal, engine, title) == note


@then(parsers.parse("пошуків у черзі {count:d}"))
def searches_queued(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    async def fetch() -> int:
        async with engine.connect() as conn:
            query = text("SELECT count(*) FROM jobs WHERE kind = 'search'")
            return await conn.scalar(query) or 0

    assert portal.call(fetch) == count
