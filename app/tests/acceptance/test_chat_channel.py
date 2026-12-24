"""Кроки для features/chat_channel.feature."""

import logging

import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from pytest_bdd import given, parsers, scenarios, then, when

import bootstrap.api
import bootstrap.worker
from bootstrap.api import create_app
from bootstrap.container import Container, build_container
from bootstrap.settings import Settings
from bootstrap.worker import build_worker
from infrastructure.telegram.messenger import TelegramMessenger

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


@given(parsers.parse('у slate.env лишилася SLATE_{name}="{value}"'))
def leftover(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(f"SLATE_{name}", value)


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
    parsers.re(r"запускаємо (?P<process>застосунок|worker)"),
    target_fixture="started",
)
def start_process(
    process: str, monkeypatch: pytest.MonkeyPatch
) -> tuple[list[Container], object]:
    """Контейнери, що зібрав процес, і сам процес (чи помилка запуску)."""
    built: list[Container] = []

    def spy(settings: Settings) -> Container:
        built.append(build_container(settings))
        return built[-1]

    monkeypatch.setattr(bootstrap.api, "build_container", spy)
    monkeypatch.setattr(bootstrap.worker, "build_container", spy)
    start = create_app if process == "застосунок" else build_worker
    try:
        return built, start(Settings())
    except Exception as error:  # крок «Тоді» перевіряє, що запуск вдався
        return built, error


@then(parsers.parse('обрано канал "{channel}"'))
def channel_is(result: Result, channel: str) -> None:
    assert isinstance(result, Settings), str(result)
    assert result.chat_channel == channel


@then("каналу чату нема")
def no_channel(result: Result) -> None:
    assert isinstance(result, Settings), str(result)
    assert result.chat_channel is None
    assert result.chat() is None


@then(parsers.parse('помилка налаштувань називає поле "{field}"'))
def error_names_field(result: Result, field: str) -> None:
    assert isinstance(result, ValidationError)
    assert [error["loc"] for error in result.errors()] == [(field,)]


@then(parsers.parse('помилка налаштувань пропонує "{allowed}" і не пропонує "{gone}"'))
def error_lists_values(result: Result, allowed: str, gone: str) -> None:
    assert isinstance(result, ValidationError)
    message = result.errors()[0]["msg"]
    assert f"'{allowed}'" in message
    assert gone not in message


@then(parsers.parse('помилка налаштувань каже "{fragment}"'))
def error_says(result: Result, fragment: str) -> None:
    assert isinstance(result, ValidationError)
    assert fragment in result.errors()[0]["msg"]


@then(parsers.parse('запуск відхилено: канал notificator прибрано, виконай "{advice}"'))
def start_refused(started: tuple[list[Container], object], advice: str) -> None:
    built, error = started
    assert built == []
    assert isinstance(error, ValidationError), repr(error)
    message = error.errors()[0]["msg"]
    assert "канал notificator прибрано" in message
    assert advice in message


@then("токена бота нема ні в repr, ні в лозі")
def token_hidden(result: Result, caplog: pytest.LogCaptureFixture) -> None:
    assert isinstance(result, Settings)
    assert "налаштування:" in caplog.text
    assert BOT_TOKEN not in repr(result)
    assert BOT_TOKEN not in caplog.text


Started = tuple[list[Container], object]


@then("контейнер підставив адаптер Telegram")
def adapter_used(started: Started) -> None:
    built, process = started
    assert not isinstance(process, Exception), repr(process)
    assert [type(container.messenger) for container in built] == [TelegramMessenger]


@then("маршрутів /chat/inbound і /chat/action нема")
def no_chat_routes(started: Started) -> None:
    _, app = started
    assert isinstance(app, FastAPI), repr(app)
    paths = app.openapi()["paths"]
    assert "/healthz" in paths
    assert not [path for path in paths if path.startswith("/chat/")]


@then("контейнер стартував без зовнішнього каналу")
def started_board_only(started: Started) -> None:
    built, process = started
    assert not isinstance(process, Exception), repr(process)
    assert [container.delivery for container in built] == [None]
