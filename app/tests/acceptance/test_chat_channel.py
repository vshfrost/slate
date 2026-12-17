"""Кроки для features/chat_channel.feature."""

import logging

import pytest
from pydantic import ValidationError
from pytest_bdd import given, parsers, scenarios, then, when

from bootstrap.api import create_app
from bootstrap.settings import Settings
from bootstrap.worker import build_worker

scenarios("features/chat_channel.feature")

BOT_TOKEN = "123456:bot-token-for-bdd"  # noqa: S105 — тестовий, не секрет
NOTIFICATOR = {
    "CHAT_TOKEN": "chat-token-for-bdd-0001",
    "NOTIFICATOR_URL": "http://notificator:8781",
    "NOTIFICATOR_TOKEN": "client-token-for-bdd-0002",
    "CHAT_CALLBACK_URL": "http://app:8000/chat/action",
}
TELEGRAM = {"TELEGRAM_BOT_TOKEN": BOT_TOKEN, "TELEGRAM_CHAT_ID": "-1001234567890"}

Result = Settings | ValidationError


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CHAT_CHANNEL", *NOTIFICATOR, *TELEGRAM):
        monkeypatch.delenv(f"SLATE_{name}", raising=False)


@given("задана лише адреса бази")
def database_url_only(monkeypatch: pytest.MonkeyPatch) -> None:
    # Engine лінивий: база в цих сценаріях не потрібна.
    monkeypatch.setenv(
        "SLATE_DATABASE_URL",
        "postgresql+psycopg://app:secret-in-test@localhost:5432/app",
    )


@given("задані поля notificator")
def notificator_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in NOTIFICATOR.items():
        monkeypatch.setenv(f"SLATE_{name}", value)


@given("поля notificator лишено порожніми")
def notificator_fields_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in NOTIFICATOR:
        monkeypatch.setenv(f"SLATE_{name}", "")


@given("задані поля telegram")
def telegram_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in TELEGRAM.items():
        monkeypatch.setenv(f"SLATE_{name}", value)


@given(parsers.re(r'канал чату в оточенні "(?P<value>[^"]*)"'))
def channel_set(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("SLATE_CHAT_CHANNEL", value)


@given(parsers.parse("SLATE_{name} не задано"))
def variable_unset(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.delenv(f"SLATE_{name}")


@given(parsers.parse("SLATE_{name} порожня"))
def variable_empty(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv(f"SLATE_{name}", "")


@when("читаємо налаштування чату", target_fixture="result")
def read_settings() -> Result:
    try:
        return Settings()
    except ValidationError as error:
        return error


@when("пишемо налаштування в лог")
def log_settings(result: Result, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        logging.getLogger("bdd").info("налаштування: %s %r", result, result)


@when(
    parsers.re(r"пробуємо запустити (?P<process>застосунок|worker)"),
    target_fixture="refusal",
)
def start_process(process: str) -> Exception:
    start = create_app if process == "застосунок" else build_worker
    with pytest.raises(Exception) as caught:  # noqa: PT011 — текст перевіряє крок «Тоді»
        start(Settings())
    return caught.value


@then(parsers.parse('обрано канал "{channel}"'))
def channel_is(result: Result, channel: str) -> None:
    assert isinstance(result, Settings), str(result)
    assert result.chat_channel == channel


@then(parsers.parse('помилка налаштувань називає поле "{field}"'))
def error_names_field(result: Result, field: str) -> None:
    assert isinstance(result, ValidationError)
    assert [error["loc"] for error in result.errors()] == [(field,)]


@then(parsers.parse('помилка налаштувань перелічує "{first}" і "{second}"'))
def error_lists_values(result: Result, first: str, second: str) -> None:
    assert isinstance(result, ValidationError)
    message = result.errors()[0]["msg"]
    assert f"'{first}'" in message
    assert f"'{second}'" in message


@then("токена бота нема ні в repr, ні в лозі")
def token_hidden(result: Result, caplog: pytest.LogCaptureFixture) -> None:
    assert isinstance(result, Settings)
    assert "налаштування:" in caplog.text
    assert BOT_TOKEN not in repr(result)
    assert BOT_TOKEN not in caplog.text


@then("запуск відмовляє: канал ще не підтримано")
def refused_as_unsupported(refusal: Exception) -> None:
    assert "ще не підтримано" in str(refusal)


@then("у відмові нема токена бота")
def refusal_without_token(refusal: Exception) -> None:
    assert BOT_TOKEN not in str(refusal)
