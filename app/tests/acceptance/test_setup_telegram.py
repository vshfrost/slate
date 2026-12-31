"""Кроки для features/setup_telegram.feature."""

import pytest
from pydantic import ValidationError
from pytest_bdd import given, parsers, scenarios, then, when

from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from bootstrap.settings import Settings
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.telegram import BotApi
from tests.support.bot_api import refusal
from tests.support.setup import FakeNetwork, FakeUfw, Session
from tests.support.setup_services import (
    Arrival,
    FakeTelegram,
    bot_added,
    group_message,
)
from tests.support.setup_tv import FakeLauncher

scenarios("features/setup_telegram.feature")

DEFAULT_WAIT_SECONDS = 600.0


@pytest.fixture
def telegram() -> FakeTelegram:
    return FakeTelegram("")


@pytest.fixture
def launcher() -> FakeLauncher:
    return FakeLauncher()


@pytest.fixture
def updates() -> list[int]:
    """Лічильник update_id."""
    return [0]


def _next_id(updates: list[int]) -> int:
    updates[0] += 1
    return updates[0]


@given(parsers.parse('бот з токеном "{token}"'))
def bot(telegram: FakeTelegram, token: str) -> None:
    telegram.token = token
    telegram.__post_init__()


@given(parsers.parse('бот з токеном "{token}" і ввімкненим privacy mode'))
def bot_private(telegram: FakeTelegram, token: str) -> None:
    bot(telegram, token)
    telegram.sees_group_messages = False


@given(parsers.parse('бот з токеном "{token}" і webhook'))
def bot_webhook(telegram: FakeTelegram, token: str) -> None:
    bot(telegram, token)
    telegram.webhook = True


@given(parsers.parse("в групі {chat:d} пише Іван з id {author:d}"))
def ivan_writes(
    telegram: FakeTelegram, updates: list[int], chat: int, author: int
) -> None:
    telegram.arrivals.append(
        Arrival(
            1.0,
            [
                group_message(
                    _next_id(updates),
                    chat_id=chat,
                    author_id=author,
                    first_name="Іван",
                )
            ],
        )
    )


@given(
    parsers.parse("в групі {chat:d} Іван з id {author:d} напише через {at:d} секунд")
)
def ivan_writes_later(
    telegram: FakeTelegram, updates: list[int], chat: int, author: int, at: int
) -> None:
    telegram.arrivals.append(
        Arrival(
            float(at),
            [
                group_message(
                    _next_id(updates),
                    chat_id=chat,
                    author_id=author,
                    first_name="Іван",
                )
            ],
        )
    )


@given(parsers.parse("в групі {chat:d} пише бот з id {author:d}"))
def bot_writes(
    telegram: FakeTelegram, updates: list[int], chat: int, author: int
) -> None:
    telegram.arrivals.append(
        Arrival(
            0.5,
            [
                group_message(
                    _next_id(updates),
                    chat_id=chat,
                    author_id=author,
                    first_name="Бот",
                    is_bot=True,
                )
            ],
        )
    )


@given(parsers.parse("в особистому чаті пише Петро з id {author:d}"))
def private_writes(telegram: FakeTelegram, updates: list[int], author: int) -> None:
    telegram.arrivals.append(
        Arrival(
            0.4,
            [
                group_message(
                    _next_id(updates),
                    chat_id=author,
                    author_id=author,
                    first_name="Петро",
                    chat_type="private",
                )
            ],
        )
    )


@given(parsers.parse("в групі {chat:d} раніше писав Олег з id {author:d}"))
def oleh_wrote(
    telegram: FakeTelegram, updates: list[int], chat: int, author: int
) -> None:
    # Уже в черзі Telegram, коли крок починає слухати.
    telegram.api.updates.append(
        group_message(
            _next_id(updates), chat_id=chat, author_id=author, first_name="Олег"
        )
    )


@given(parsers.parse('в групі {chat:d} Олег з id {author:d} пише "{text}"'))
def oleh_writes(
    telegram: FakeTelegram, updates: list[int], chat: int, author: int, text: str
) -> None:
    telegram.arrivals.append(
        Arrival(
            0.5,
            [
                group_message(
                    _next_id(updates),
                    chat_id=chat,
                    author_id=author,
                    first_name="Олег",
                    text=text,
                )
            ],
        )
    )


@given(parsers.parse("в групу {chat:d} Олег з id {author:d} додає бота"))
def oleh_adds_bot(
    telegram: FakeTelegram, updates: list[int], chat: int, author: int
) -> None:
    telegram.arrivals.append(
        Arrival(
            0.5,
            [
                bot_added(
                    _next_id(updates),
                    chat_id=chat,
                    author_id=author,
                    first_name="Олег",
                )
            ],
        )
    )


@given("служба slate-telegram працює")
def service_running(telegram: FakeTelegram, launcher: FakeLauncher) -> None:
    launcher.active.add("slate-telegram.service")
    telegram.other_reader = lambda: launcher.is_active("slate-telegram.service")


def _run(
    session: Session, telegram: FakeTelegram, launcher: FakeLauncher, wait: float
) -> None:
    steps = build_steps(
        FakeNetwork([]),
        LocalFolders(),
        UfwFirewall(FakeUfw()),
        telegram=BotApi(urlopen=telegram.urlopen, monotonic=telegram.monotonic),
        group_wait_seconds=wait,
        launcher=launcher,
    )
    try:
        Setup(steps, session.prompter(), session.settings).run("telegram")
    except SetupError as error:
        session.error = error


@when('запускають крок "telegram"')
def run_telegram(
    session: Session, telegram: FakeTelegram, launcher: FakeLauncher
) -> None:
    _run(session, telegram, launcher, DEFAULT_WAIT_SECONDS)


@when(
    parsers.parse('запускають крок "telegram" з очікуванням {wait:d} секунд на спробу')
)
def run_telegram_waiting(
    session: Session, telegram: FakeTelegram, launcher: FakeLauncher, wait: int
) -> None:
    _run(session, telegram, launcher, float(wait))


@then(parsers.parse('бот отримав getMe з токенами "{tokens}"'))
def get_me_tokens(session: Session, telegram: FakeTelegram, tokens: str) -> None:
    assert session.error is None, session.error
    assert telegram.asked_tokens[: len(tokens.split(", "))] == tokens.split(", ")


@then(parsers.parse('після зупинки у файлі налаштувань "{key}" дорівнює "{value}"'))
def env_equals_after_stop(session: Session, key: str, value: str) -> None:
    assert session.settings.read()[key] == value


@then(parsers.parse('майстер зупинився з порадою пройти крок "{name}"'))
def advise_step(session: Session, name: str) -> None:
    assert isinstance(session.error, SetupError)
    assert f"slate setup {name}" in str(session.error)


@then("майстер зупинився з поясненням про webhook")
def stopped_webhook(session: Session) -> None:
    assert isinstance(session.error, SetupError)
    assert "webhook" in str(session.error)


@then("службу slate-telegram зупинено й запущено знову")
def service_restarted(launcher: FakeLauncher) -> None:
    assert launcher.stopped == ["slate-telegram.service"]
    assert launcher.restarted == ["slate-telegram.service"]


@given("Telegram не приймає повідомлень бота в групу")
def send_refused(telegram: FakeTelegram) -> None:
    telegram.api.answer(
        "sendMessage", refusal(403, "Forbidden: not enough rights to send")
    )


@then(
    parsers.parse(
        "бот надіслав у групу {chat:d} повідомлення з кнопками «🔎 Знайти» і «🍿 Що є» для всіх"
    )
)
def button_sent(session: Session, telegram: FakeTelegram, chat: int) -> None:
    assert session.error is None, session.error
    sent = telegram.api.bodies("sendMessage")
    assert [str(body["chat_id"]) for body in sent] == [str(chat)]
    assert sent[0]["reply_markup"] == {
        "keyboard": [[{"text": "/find\n🔎 Знайти"}, {"text": "/now\n🍿 Що є"}]],
        "is_persistent": True,
        "resize_keyboard": True,
    }


@then(
    parsers.parse(
        "підказка майстра в групі {chat:d} називає кнопки «🔎 Знайти» і «🍿 Що є» без команди"
    )
)
def hint_names_buttons(session: Session, telegram: FakeTelegram, chat: int) -> None:
    assert session.error is None, session.error
    (sent,) = telegram.api.bodies("sendMessage")
    assert str(sent["chat_id"]) == str(chat)
    assert "«🔎 Знайти»" in sent["text"]
    assert "«🍿 Що є»" in sent["text"]
    assert "/find" not in sent["text"]
    assert "/now" not in sent["text"]


@then("бот нічого не надіслав у групу")
def nothing_sent(telegram: FakeTelegram) -> None:
    assert telegram.api.bodies("sendMessage") == []


@then(parsers.parse('slate читає цей slate.env: канал "{channel}"'))
def settings_load(
    session: Session, monkeypatch: pytest.MonkeyPatch, channel: str
) -> None:
    # Так systemd передає службам значення файлу: як змінні оточення.
    for key, value in session.settings.read().items():
        monkeypatch.setenv(key, value)
    try:
        settings = Settings()
    except ValidationError as error:
        raise AssertionError(f"налаштування відхилено: {error}") from None
    assert settings.chat_channel == channel
