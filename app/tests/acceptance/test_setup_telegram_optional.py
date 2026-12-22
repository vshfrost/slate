"""Кроки для features/setup_telegram_optional.feature: загальний прохід майстра з кроками `telegram` і `launch`."""

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from infrastructure.setup.telegram import BotApi
from tests.support.setup import FakeNetwork, FakeUfw, Session
from tests.support.setup_services import Arrival, FakeTelegram, group_message
from tests.support.setup_tv import FakeLauncher

scenarios("features/setup_telegram_optional.feature")

WAIT_SECONDS = 600.0


@pytest.fixture
def telegram() -> FakeTelegram:
    return FakeTelegram("")


@pytest.fixture
def launcher() -> FakeLauncher:
    return FakeLauncher()


@given(parsers.parse('бот з токеном "{token}"'))
def bot(telegram: FakeTelegram, token: str) -> None:
    telegram.token = token
    telegram.__post_init__()


@given(parsers.parse("в групі {chat:d} пише Іван з id {author:d}"))
def ivan_writes(telegram: FakeTelegram, chat: int, author: int) -> None:
    telegram.arrivals.append(
        Arrival(
            1.0,
            [group_message(1, chat_id=chat, author_id=author, first_name="Іван")],
        )
    )


def _run(
    session: Session,
    telegram: FakeTelegram,
    launcher: FakeLauncher,
    only: str | None,
) -> None:
    steps = build_steps(
        FakeNetwork([]),
        LocalFolders(),
        UfwFirewall(FakeUfw()),
        telegram=BotApi(urlopen=telegram.urlopen, monotonic=telegram.monotonic),
        group_wait_seconds=WAIT_SECONDS,
        launcher=launcher,
    )
    chosen = [step for step in steps if step.name in ("telegram", "launch")]
    try:
        Setup(chosen, session.prompter(), session.settings).run(only)
    except SetupError as error:
        session.error = error


@when("запускають загальний прохід")
def run_guided(
    session: Session, telegram: FakeTelegram, launcher: FakeLauncher
) -> None:
    _run(session, telegram, launcher, None)


@when('запускають крок "telegram"')
def run_step(session: Session, telegram: FakeTelegram, launcher: FakeLauncher) -> None:
    _run(session, telegram, launcher, "telegram")


@then("майстер дійшов до кінця")
def finished(session: Session) -> None:
    assert session.error is None, session.error


@then(parsers.parse('майстер питав "{key}"'))
def asked(session: Session, key: str) -> None:
    assert key in session.asked


@then(parsers.parse('майстер не питав "{key}"'))
def not_asked(session: Session, key: str) -> None:
    assert key not in session.asked


@then("токен бота не питали")
def token_not_asked(session: Session) -> None:
    assert "SLATE_TELEGRAM_BOT_TOKEN" not in session.asked


@then("до Telegram запитів не було")
def no_requests(telegram: FakeTelegram) -> None:
    assert telegram.asked_tokens == []


@then(parsers.parse('служби запущено "{names}"'))
def restarted(launcher: FakeLauncher, names: str) -> None:
    assert launcher.restarted == names.split(", ")


@then(parsers.parse('служби ввімкнено "{names}"'))
def enabled(launcher: FakeLauncher, names: str) -> None:
    assert launcher.enabled == [name for name in names.split(", ") if name]


@then("жодну службу не ввімкнено")
def nothing_enabled(launcher: FakeLauncher) -> None:
    assert launcher.enabled == []
