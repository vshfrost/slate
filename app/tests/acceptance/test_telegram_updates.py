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

from bootstrap.telegram import main
from domain.identity.access import Action
from tests.support.bot_api import FakeBotApi, refusal
from tests.support.telegram import register_person, telegram_people
from tests.support.updates import (
    CHAT,
    OTHER_CHAT,
    OTHER_TOKEN,
    TOKEN,
    VERSION,
    Bot,
    click,
    message,
)

scenarios(
    "features/telegram_inbound.feature",
    "features/telegram_buttons.feature",
    "features/telegram_offset.feature",
    "features/telegram_menu.feature",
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


@then(parsers.parse('бот надіслав повідомлення з текстом "{body}"'))
def sent_text(bot: Bot, body: str) -> None:
    (sent,) = bot.sent()
    assert sent.endswith(f"\n\n{body}"), sent


@given("Telegram раз не відповідає на getMe")
def get_me_fails(bot: Bot) -> None:
    bot.api.answer("getMe", network_error())


# --- меню


@given("Telegram відмовляє в реєстрації меню з причиною, де є токен")
def menu_refused(bot: Bot) -> None:
    bot.api.answer(
        "setMyCommands", refusal(400, f"Bad Request: BOT_COMMAND_INVALID {TOKEN}")
    )


@given("реєстрація меню раз падає по мережі")
def menu_unreachable(bot: Bot) -> None:
    bot.api.answer("setMyCommands", network_error())


@then("меню зареєстровано один раз з командами:")
def menu_registered(bot: Bot, datatable: list[list[str]]) -> None:
    expected = [{"command": c, "description": d} for c, d in datatable[1:]]
    assert bot.api.bodies("setMyCommands") == [{"commands": expected}]


@then(parsers.parse("реєстрацій меню було {count:d}"))
def menu_attempts(bot: Bot, count: int) -> None:
    assert len(bot.api.bodies("setMyCommands")) == count


@then("обидва запуски надіслали те саме меню без повторів")
def menu_not_duplicated(bot: Bot) -> None:
    bodies = bot.api.bodies("setMyCommands")
    assert len(bodies) == 2, bodies
    assert bodies[0] == bodies[1]
    names = [command["command"] for command in bodies[0]["commands"]]
    assert names
    assert len(names) == len(set(names)), names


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


# --- позиція й помилки


@given('у черзі три команди "/version"')
def three_commands(bot: Bot) -> None:
    bot.api.updates.extend(message(n, "/version") for n in (10, 11, 12))


@when("процес зупиняють під час першої відповіді")
def stopped_midway(bot: Bot) -> None:
    bot.run(stop_on="sendMessage")


@then(parsers.parse("наступний getUpdates просить з позиції {offset:d}"))
def asked_from(bot: Bot, offset: int) -> None:
    assert bot.api.bodies("getUpdates")[-1]["offset"] == offset


@given("минув тиждень і день")
def week_passed(portal: BlockingPortal, engine: AsyncEngine) -> None:
    execute(
        portal,
        engine,
        "UPDATE telegram_offsets SET saved_at = saved_at - interval '8 days'",
    )


@given(parsers.parse("Telegram почав нумерацію заново з {update_id:d}"))
def renumbered(bot: Bot, update_id: int) -> None:
    bot.api.updates[:] = [message(update_id, "/version")]


@when("процес з іншим токеном забирає оновлення")
def other_bot_runs(bot: Bot) -> None:
    bot.run(token=OTHER_TOKEN)


def network_error() -> Exception:
    return urllib.error.URLError(f"no route to /bot{TOKEN}/")


@given(parsers.re(r"getUpdates двічі (?P<failure>.+)"))
def get_updates_fails_twice(bot: Bot, failure: str) -> None:
    answer = {
        "падає по мережі": network_error(),
        "відповідає 500": refusal(500, f"Internal Server Error bot{TOKEN}"),
        "відповідає не тим": (200, {"ok": True, "result": TOKEN}),
    }[failure.strip()]
    bot.api.answer("getUpdates", answer, answer)


@given(parsers.parse("getUpdates {count:d} разів падає по мережі"))
def get_updates_fails(bot: Bot, count: int) -> None:
    bot.api.answer("getUpdates", *[network_error() for _ in range(count)])


@given("getUpdates відповідає 409")
def get_updates_conflict(bot: Bot) -> None:
    bot.api.answer(
        "getUpdates", refusal(409, "Conflict: terminated by other getUpdates request")
    )


@given(parsers.re(r"обробка падає (?P<count>\d+) раз(и|ів)?"))
def handling_fails(bot: Bot, count: str) -> None:
    # Виняток, якого адаптер Messenger не чекає: як збій коду чи бази під час сценарію.
    bot.api.answer(
        "sendMessage", *[RuntimeError(f"boom {TOKEN}") for _ in range(int(count))]
    )


@then(parsers.re(r'паузи процесу були "(?P<pauses>[^"]*)"'))
def paused(bot: Bot, pauses: str) -> None:
    assert bot.pauses == [float(p) for p in pauses.split(", ") if p]


@then(parsers.parse("надсилань було {count:d}"))
def sends(bot: Bot, count: int) -> None:
    assert len(bot.sent()) == count, bot.sent()


@then(parsers.parse('в лозі є "{fragment}" і нема токена'))
def logged(caplog: pytest.LogCaptureFixture, fragment: str) -> None:
    assert fragment in caplog.text
    assert TOKEN not in caplog.text


@when("запускаємо процес з каналом notificator", target_fixture="exit_error")
def start_with_notificator(
    monkeypatch: pytest.MonkeyPatch, database_url: str
) -> SystemExit:
    for name, value in {
        "DATABASE_URL": database_url,
        "CHAT_CHANNEL": "notificator",
        "CHAT_TOKEN": "chat-token-for-bdd-0001",
        "NOTIFICATOR_URL": "http://notificator:8781",
        "NOTIFICATOR_TOKEN": "client-token-for-bdd-0002",
        "CHAT_CALLBACK_URL": "http://app:8000/chat/action",
    }.items():
        monkeypatch.setenv(f"SLATE_{name}", value)
    with pytest.raises(SystemExit) as error:
        main()
    return error.value


@then(parsers.parse('процес виходить з помилкою про "{name}"'))
def exit_names(exit_error: SystemExit, name: str) -> None:
    assert name in str(exit_error.code)
    assert str(CHAT) not in str(exit_error.code)
