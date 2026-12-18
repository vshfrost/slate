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

from tests.support.bot_api import FakeBotApi
from tests.support.telegram import register_person, telegram_people
from tests.support.updates import (
    OTHER_CHAT,
    TOKEN,
    VERSION,
    Bot,
    message,
)

scenarios(
    "features/telegram_inbound.feature",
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
