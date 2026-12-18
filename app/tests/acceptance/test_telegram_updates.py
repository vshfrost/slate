"""Кроки для features/telegram_inbound, telegram_buttons і telegram_offset: процес getUpdates."""

import logging
import urllib.error
import urllib.request
from collections.abc import Iterator

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from domain.identity.access import Action
from tests.support.bot_api import FakeBotApi, refusal
from tests.support.telegram import register_person, telegram_people
from tests.support.updates import (
    OTHER_CHAT,
    TOKEN,
    VERSION,
    Bot,
    click,
    message,
)

scenarios(
    "features/telegram_inbound.feature",
    "features/telegram_buttons.feature",
)


@pytest.fixture
def bot(
    monkeypatch: pytest.MonkeyPatch,
    portal: BlockingPortal,
    engine: AsyncEngine,
    database_url: str,
    caplog: pytest.LogCaptureFixture,
) -> Iterator[Bot]:
    caplog.set_level(logging.INFO)
    api = FakeBotApi(TOKEN)
    monkeypatch.setattr(urllib.request, "urlopen", api.urlopen)
    bot = Bot(portal=portal, database_url=database_url, api=api)
    yield bot
    bot.close()


def execute(
    portal: BlockingPortal, engine: AsyncEngine, sql: str, **params: object
) -> None:
    async def run() -> None:
        async with engine.begin() as conn:
            await conn.execute(text(sql), params)

    portal.call(run)


@given(parsers.parse('людина "{chat_user_id}" з імʼям "{name}" вже є в базі'))
def known_person(
    portal: BlockingPortal, engine: AsyncEngine, chat_user_id: str, name: str
) -> None:
    register_person(
        portal, engine, chat_user_id, "00000000-0000-0000-0000-000000000042", name
    )


@when("процес забирає оновлення")
@given("процес забрав оновлення")
def process_runs(bot: Bot) -> None:
    bot.run()


def versions(bot: Bot) -> int:
    return sum(body.endswith(f"slate {VERSION}") for body in bot.sent())


@then(parsers.re(r"бот відповів версією (?P<count>\d+) раз(и|ів)?"))
def answered_version(bot: Bot, count: str) -> None:
    assert versions(bot) == int(count), bot.sent()


@then(parsers.parse('в базі людина "{chat_user_id}" має імʼя "{name}"'))
def person_named(
    portal: BlockingPortal, engine: AsyncEngine, chat_user_id: str, name: str
) -> None:
    names = {p[0]: p[2] for p in telegram_people(portal, engine)}
    assert names.get(chat_user_id) == name, names


@then("бот нічого не надіслав")
def nothing_sent(bot: Bot) -> None:
    assert bot.sent() == []
    # Оновлення забране: Telegram більше його не віддасть.
    assert bot.api.bodies("getUpdates")[-1]["offset"] > bot.api.updates[-1]["update_id"]


@given(
    parsers.re(
        r'у черзі повідомлення "(?P<body>[^"]*)" від людини (?P<sender>\d+) '
        r'"(?P<first>[^"]*)" "(?P<last>[^"]*)"'
    )
)
def queued_message(bot: Bot, body: str, sender: str, first: str, last: str) -> None:
    bot.api.updates.append(
        message(10, body, sender=int(sender), first_name=first, last_name=last)
    )


@given(
    parsers.re(r'у черзі повідомлення "(?P<body>[^"]*)" (?P<where>з .+|особ.+|від і.+)')
)
def queued_foreign(bot: Bot, body: str, where: str) -> None:
    where = where.strip()
    update = {
        "з іншого чату": message(10, body, sender=2002, chat=OTHER_CHAT),
        "особисто боту": message(10, body, sender=2002, chat=2002, chat_type="private"),
        "від іншого бота": message(10, body, sender=2002, is_bot=True),
    }[where]
    bot.api.updates.append(update)


@given(
    parsers.re(r"у черзі (?P<kind>службова подія|порожній текст) від нової людини 2002")
)
def queued_without_text(bot: Bot, kind: str) -> None:
    body = None if kind == "службова подія" else "   "
    bot.api.updates.append(message(10, body, sender=2002))


@then(parsers.parse('в базі лише людина "{chat_user_id}" з імʼям "{name}"'))
def only_person(
    portal: BlockingPortal, engine: AsyncEngine, chat_user_id: str, name: str
) -> None:
    assert [(p[0], p[2]) for p in telegram_people(portal, engine)] == [
        (chat_user_id, name)
    ]


@then(parsers.parse('бот вітає "{name}" і відповідає версією'))
def welcomed(bot: Bot, name: str) -> None:
    welcome, version = bot.sent()
    assert welcome.startswith(f"<b>Вітаю, {name}!</b>")
    assert version.endswith(f"slate {VERSION}")


# --- кнопки


@given(parsers.parse('бот надіслав кнопку "{action}"'), target_fixture="button")
def sent_button(bot: Bot, action: str) -> str:
    return bot.push_button(Action(action))


@given("бот надіслав кнопку гортання пошуку, якого вже нема", target_fixture="button")
def sent_page_button(bot: Bot) -> str:
    return bot.push_button(Action.PAGE, search="0" * 32, page=2)


@given("у черзі натискання цієї кнопки")
def queued_click(bot: Bot, button: str) -> None:
    bot.api.updates.append(click(10, button))


@given("у черзі натискання цієї кнопки в іншому чаті")
def queued_foreign_click(bot: Bot, button: str) -> None:
    bot.api.updates.append(click(10, button, chat=OTHER_CHAT))


@given(parsers.parse('у черзі натискання цієї кнопки людиною {sender:d} "{name}"'))
def queued_new_click(bot: Bot, button: str, sender: int, name: str) -> None:
    bot.api.updates.append(click(10, button, sender=sender, first_name=name))


@given("у черзі натискання з невідомим ключем")
def queued_unknown_click(bot: Bot) -> None:
    bot.api.updates.append(click(10, "unknown.0123456789abcdef"))


@given(parsers.parse("у черзі натискання кнопки, якій {days:d} день"))
def queued_old_click(
    bot: Bot, portal: BlockingPortal, engine: AsyncEngine, days: int
) -> None:
    button = bot.push_button(Action.VERSION)
    execute(
        portal,
        engine,
        "UPDATE chat_messages SET created_at = now() - make_interval(days => :days)",
        days=days,
    )
    bot.api.updates.append(click(10, button))


@given(parsers.parse('Telegram відповідає на "{method}" кодом {status:d}'))
def method_refused(bot: Bot, method: str, status: int) -> None:
    bot.api.answer(method, refusal(status, "Bad Request: query is too old"))


@then("на натискання відповіли без тексту")
def answered_silently(bot: Bot) -> None:
    assert bot.answers() == [{"callback_query_id": "q10"}]


@then(parsers.parse('на натискання відповіли "{reply}"'))
def answered_with(bot: Bot, reply: str) -> None:
    assert bot.answers() == [
        {"callback_query_id": "q10", "text": reply, "show_alert": True}
    ]


@then("на натискання не відповідали")
def not_answered(bot: Bot) -> None:
    assert bot.answers() == []


@then(parsers.parse('бот надіслав повідомлення з заголовком "{title}"'))
def titled(bot: Bot, title: str) -> None:
    (body,) = bot.sent()
    assert body.startswith(f"<b>{title}</b>"), body
