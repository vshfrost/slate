"""Кроки для features/composition.feature."""

from collections.abc import Mapping
from pathlib import Path

import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from pytest_bdd import given, parsers, scenarios, then, when

from application.jobs.processor import JobHandler
from bootstrap.api import container_of, create_app
from bootstrap.container import Container, build_container
from bootstrap.settings import Settings
from bootstrap.worker import job_handlers

scenarios("features/composition.feature")

PREFIX = "SLATE_"
TEST_DATABASE_URL = "postgresql+psycopg://app:secret-in-test@localhost:5432/app"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "ENVIRONMENT", "API_HOST", "API_PORT", "BASE_PATH", "DATABASE_URL", "VERSION",
        "CHAT_TOKEN", "NOTIFICATOR_URL", "NOTIFICATOR_TOKEN", "CHAT_CALLBACK_URL",
        "CHAT_BOT", "BOOTSTRAP_USERS", "TORRSERVER_URL", "STREAM_BASE_URL", "STRM_DIR",
        "DOWNLOAD_LIMIT_GB", "TV_DOLBY_VISION", "TV_MAX_MBPS",
    ):  # fmt: skip
        monkeypatch.delenv(f"{PREFIX}{name}", raising=False)


@pytest.fixture
def apps() -> list[FastAPI]:
    return []


@given("в оточенні задана адреса бази")
def database_url_set(monkeypatch: pytest.MonkeyPatch) -> None:
    # Engine лінивий: адреса потрібна налаштуванням, сама база в цих сценаріях — ні.
    monkeypatch.setenv(f"{PREFIX}DATABASE_URL", TEST_DATABASE_URL)
    # Налаштування чату обов'язкові, але самі ці сценарії їх не перевіряють.
    monkeypatch.setenv(f"{PREFIX}CHAT_TOKEN", "chat-token-for-bdd-0001")
    monkeypatch.setenv(f"{PREFIX}NOTIFICATOR_URL", "http://notificator:8781")
    monkeypatch.setenv(f"{PREFIX}NOTIFICATOR_TOKEN", "client-token-for-bdd-0002")
    monkeypatch.setenv(f"{PREFIX}CHAT_CALLBACK_URL", "http://app:8000/chat/action")


@given("в оточенні нема адреси бази")
def database_url_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(f"{PREFIX}DATABASE_URL", raising=False)


@given(parsers.parse('в оточенні SLATE_{name}="{value}"'))
@when(parsers.parse('в оточенні SLATE_{name}="{value}"'))
def env_set(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(f"{PREFIX}{name}", value)


@when(parsers.parse("створюємо застосунки з портами {first:d} і {second:d}"))
def create_two_apps(apps: list[FastAPI], first: int, second: int) -> None:
    apps += [
        create_app(Settings(environment="test", api_port=first)),
        create_app(Settings(environment="test", api_port=second)),
    ]


@then("це різні застосунки з різними контейнерами")
def apps_differ(apps: list[FastAPI]) -> None:
    first, second = apps
    assert first is not second
    assert container_of(first) is not container_of(second)


@then(parsers.parse("їхні налаштування мають порти {first:d} і {second:d}"))
def apps_ports(apps: list[FastAPI], first: int, second: int) -> None:
    assert [container_of(app).settings.api_port for app in apps] == [first, second]


@when("двічі збираємо контейнер з однаковими налаштуваннями", target_fixture="built")
def build_twice() -> list[Container]:
    settings = Settings(environment="test")
    return [build_container(settings), build_container(settings)]


@then("це різні контейнери")
def containers_differ(built: list[Container]) -> None:
    assert built[0] is not built[1]


@when("створюємо застосунок без явних налаштувань")
@when("створюємо застосунок")
@when("створюємо ще один застосунок")
def create_default_app(apps: list[FastAPI]) -> None:
    apps.append(create_app())


@then(parsers.parse('порт {port:d} і середовище "{environment}"'))
def port_and_environment(apps: list[FastAPI], port: int, environment: str) -> None:
    settings = container_of(apps[0]).settings
    assert (settings.api_port, settings.environment) == (port, environment)


@then(parsers.parse("перший застосунок має порт {first:d}, а другий {second:d}"))
def ports_per_app(apps: list[FastAPI], first: int, second: int) -> None:
    assert [container_of(app).settings.api_port for app in apps] == [first, second]


@when("пробуємо змінити порт у налаштуваннях", target_fixture="attempt")
def change_port() -> object:
    settings = Settings()

    def attempt() -> None:
        settings.api_port = 1  # type: ignore[misc]

    return attempt


@then("налаштування відхиляють зміну")
def settings_are_frozen(attempt: object) -> None:
    assert callable(attempt)
    with pytest.raises(ValidationError):
        attempt()


@given("адресу потоку в оточенні лишено порожньою")
def empty_stream_base(monkeypatch: pytest.MonkeyPatch) -> None:
    # Так compose передає незадану змінну.
    monkeypatch.setenv(f"{PREFIX}STREAM_BASE_URL", "")


@when("читаємо налаштування", target_fixture="settings_result")
def read_settings() -> Settings | ValidationError:
    try:
        return Settings()
    except ValidationError as error:
        return error


@then("налаштування відхилено")
def settings_rejected(settings_result: Settings | ValidationError) -> None:
    assert isinstance(settings_result, ValidationError)


@then(parsers.parse('налаштування відхилено з помилкою про "{field}"'))
def settings_rejected_about(
    settings_result: Settings | ValidationError, field: str
) -> None:
    assert isinstance(settings_result, ValidationError)
    assert field in str(settings_result)


@then(parsers.parse('пароль "{secret}" не видно в repr налаштувань'))
def password_hidden(settings_result: Settings | ValidationError, secret: str) -> None:
    assert isinstance(settings_result, Settings)
    assert settings_result.database_url.get_secret_value() == TEST_DATABASE_URL
    assert secret not in repr(settings_result)


@when(parsers.parse('створюємо застосунок з base path "{base_path}"'))
def create_with_base_path(apps: list[FastAPI], base_path: str) -> None:
    apps.append(create_app(Settings(base_path=base_path)))


@then(parsers.parse('root_path застосунку дорівнює "{base_path}"'))
def root_path_is(apps: list[FastAPI], base_path: str) -> None:
    assert apps[0].root_path == base_path


@when("в стан застосунку кладемо сторонній обʼєкт", target_fixture="foreign_app")
def foreign_state() -> FastAPI:
    app = create_app(Settings(environment="test"))
    app.state.container = object()
    return app


@then(parsers.parse('контейнер із застосунку не читається, помилка згадує "{word}"'))
def container_rejected(foreign_app: FastAPI, word: str) -> None:
    with pytest.raises(TypeError, match=word):
        container_of(foreign_app)


@then(parsers.parse('engine працює на драйвері "{driver}"'))
def engine_driver(apps: list[FastAPI], driver: str) -> None:
    assert container_of(apps[0]).engine.dialect.driver == driver


@then("кожен виклик unit of work дає новий обʼєкт")
def uow_is_fresh(apps: list[FastAPI]) -> None:
    container = container_of(apps[0])
    assert container.unit_of_work() is not container.unit_of_work()


@then(
    parsers.parse(
        'адреса TorrServer "{torrserver}", адреса потоку "{stream}", тека .strm "{folder}"'
    )
)
def stream_settings(
    settings_result: Settings | ValidationError,
    torrserver: str,
    stream: str,
    folder: str,
) -> None:
    assert isinstance(settings_result, Settings)
    assert str(settings_result.torrserver_url).rstrip("/") == torrserver
    assert str(settings_result.stream_base_url).rstrip("/") == stream
    assert settings_result.strm_dir == folder


@given("ліміт і профіль ТВ в оточенні лишено порожніми")
def empty_server_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DOWNLOAD_LIMIT_GB", "TV_DOLBY_VISION", "TV_MAX_MBPS"):
        monkeypatch.setenv(f"{PREFIX}{name}", "")


@then("адресу потоку не задано")
def no_stream_settings(settings_result: Settings | ValidationError) -> None:
    assert isinstance(settings_result, Settings)
    assert settings_result.stream_base_url is None


@then(
    parsers.parse(
        'ліміт скачувань {limit:d} ГБ, Dolby Vision "{dolby}", '
        "межа бітрейту ТВ {mbps:d} Мбіт/с"
    )
)
def server_profile(
    settings_result: Settings | ValidationError, limit: int, dolby: str, mbps: int
) -> None:
    assert isinstance(settings_result, Settings)
    assert (
        settings_result.download_limit_gb,
        settings_result.tv_dolby_vision,
        settings_result.tv_max_mbps,
    ) == (limit, dolby == "увімкнено", mbps)


@then("налаштування прочитано без жодного поля про TMDB")
def settings_without_tmdb(settings_result: Settings | ValidationError) -> None:
    assert isinstance(settings_result, Settings), str(settings_result)
    assert [name for name in Settings.model_fields if "tmdb" in name] == []


@then("застосунок із цих налаштувань збирається")
def container_builds(settings_result: Settings | ValidationError) -> None:
    assert isinstance(settings_result, Settings), str(settings_result)
    assert build_container(settings_result).settings is settings_result


@when("збираємо обробники задач воркера", target_fixture="handlers")
def worker_handlers() -> Mapping[str, JobHandler]:
    return job_handlers(build_container(Settings()))


@then(parsers.parse('серед них є "{first}" і "{second}"'))
def has_handlers(handlers: Mapping[str, JobHandler], first: str, second: str) -> None:
    assert {first, second} <= set(handlers)


REPO = Path(__file__).resolve().parents[3]


@when("читаємо infra/.env.example")
def read_env_example(outcome_example: dict[str, str]) -> None:
    text = (REPO / "infra" / ".env.example").read_text()
    for line in text.splitlines():
        key, _, _ = line.partition("=")
        outcome_example[key.strip().removeprefix("# ")] = line


@then(
    parsers.parse(
        "в ньому нема SLATE_TIMEZONE, SLATE_SERIES_CHECK_TIMES, SLATE_REMUX_DV_CONVERT, SLATE_DOWNLOAD_LIMIT_GB, SLATE_TV_DOLBY_VISION і SLATE_TV_MAX_MBPS"
    )
)
def no_database_keys(outcome_example: dict[str, str]) -> None:
    kept = {
        "SLATE_TIMEZONE",
        "SLATE_SERIES_CHECK_TIMES",
        "SLATE_REMUX_DV_CONVERT",
        "SLATE_DOWNLOAD_LIMIT_GB",
        "SLATE_TV_DOLBY_VISION",
        "SLATE_TV_MAX_MBPS",
    } & set(outcome_example)
    assert not kept, f"у .env.example лишились ключі, що живуть у базі: {sorted(kept)}"


@pytest.fixture
def outcome_example() -> dict[str, str]:
    return {}
