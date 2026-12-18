"""Кроки для features/identity.feature і features/bootstrap_users.feature."""

import re

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import ValidationError
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.identity.provision import ProvisionEntry, ProvisionUsers
from bootstrap.settings import Settings
from bootstrap.users import provision_users
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from tests.support.ids import SequentialIds
from tests.support.telegram import register_person, telegram_people

scenarios("features/identity.feature", "features/bootstrap_users.feature")

PREFIX = "SLATE_"
CHAT_TOKEN = "chat-token-for-bdd-0001"  # noqa: S105
NOTIFICATOR_TOKEN = "client-token-for-bdd-0002"  # noqa: S105


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "ENVIRONMENT", "API_HOST", "API_PORT", "BASE_PATH", "DATABASE_URL", "VERSION",
        "CHAT_TOKEN", "NOTIFICATOR_URL", "NOTIFICATOR_TOKEN", "CHAT_CALLBACK_URL",
        "CHAT_BOT", "BOOTSTRAP_USERS",
    ):  # fmt: skip
        monkeypatch.delenv(f"{PREFIX}{name}", raising=False)


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def provision(uow: UnitOfWorkFactory, ids: SequentialIds) -> ProvisionUsers:
    return ProvisionUsers(uow=uow, ids=ids)


def _provision_one(
    portal: BlockingPortal, provision: ProvisionUsers, chat_user_id: str, role: str
) -> None:
    entry = ProvisionEntry(ChatUserId(chat_user_id), Role(role))
    portal.call(provision.execute, [entry])


@given(parsers.parse('bootstrap задав користувача "{chat_user_id}" з роллю "{role}"'))
@when(parsers.parse('bootstrap задає користувача "{chat_user_id}" з роллю "{role}"'))
def bootstrap_user(
    portal: BlockingPortal, provision: ProvisionUsers, chat_user_id: str, role: str
) -> None:
    _provision_one(portal, provision, chat_user_id, role)


async def _find(uow: UnitOfWorkFactory, chat_user_id: str) -> Role | None:
    async with uow() as tx:
        user = await tx.users.find_by_chat_user_id(ChatUserId(chat_user_id))
        return None if user is None else user.role


async def _count(uow: UnitOfWorkFactory) -> int:
    async with uow() as tx:
        return await tx.users.count()


@then(parsers.parse('користувач "{chat_user_id}" має роль "{role}"'))
def user_has_role(
    portal: BlockingPortal, uow: UnitOfWorkFactory, chat_user_id: str, role: str
) -> None:
    assert portal.call(_find, uow, chat_user_id) is Role(role)


@then(parsers.parse('користувача "{chat_user_id}" немає'))
def user_absent(
    portal: BlockingPortal, uow: UnitOfWorkFactory, chat_user_id: str
) -> None:
    assert portal.call(_find, uow, chat_user_id) is None


@then(parsers.re(r"в базі (?P<count>\d+) (?:користувач|користувачі|користувачів)"))
def users_count(portal: BlockingPortal, uow: UnitOfWorkFactory, count: str) -> None:
    assert portal.call(_count, uow) == int(count)


# --- bootstrap_users.feature -----------------------------------------------------------


@given("в оточенні задані налаштування чату")
def chat_settings(monkeypatch: pytest.MonkeyPatch, database_url: str) -> None:
    monkeypatch.setenv(f"{PREFIX}DATABASE_URL", database_url)
    monkeypatch.setenv(f"{PREFIX}CHAT_TOKEN", CHAT_TOKEN)
    monkeypatch.setenv(f"{PREFIX}NOTIFICATOR_URL", "http://notificator:8781")
    monkeypatch.setenv(f"{PREFIX}NOTIFICATOR_TOKEN", NOTIFICATOR_TOKEN)
    monkeypatch.setenv(f"{PREFIX}CHAT_CALLBACK_URL", "http://app:8000/chat/action")


@given(parsers.parse('в оточенні SLATE_BOOTSTRAP_USERS="{value}"'))
def bootstrap_env(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(f"{PREFIX}BOOTSTRAP_USERS", value)


@when("читаємо налаштування", target_fixture="settings_result")
def read_settings() -> Settings | ValidationError:
    try:
        return Settings()
    except ValidationError as error:
        return error


@then(parsers.parse("початкові користувачі: {pairs}"))
def bootstrap_users_are(
    settings_result: Settings | ValidationError, pairs: str
) -> None:
    assert isinstance(settings_result, Settings)
    expected = tuple(
        (match[0], Role(match[1]))
        for match in re.findall(r'"([^"]+)" (admin|user)', pairs)
    )
    assert settings_result.bootstrap_users == expected
    assert len(expected) == 2


@then("початкових користувачів нема")
def no_bootstrap_users(settings_result: Settings | ValidationError) -> None:
    assert isinstance(settings_result, Settings)
    assert settings_result.bootstrap_users == ()


@then(parsers.parse('налаштування відхилено з помилкою про "{field}"'))
def settings_rejected_about(
    settings_result: Settings | ValidationError, field: str
) -> None:
    assert isinstance(settings_result, ValidationError)
    assert field in str(settings_result)


@then("токени чату не видно в repr налаштувань")
def tokens_hidden(settings_result: Settings | ValidationError) -> None:
    assert isinstance(settings_result, Settings)
    assert settings_result.chat_token is not None
    assert settings_result.notificator_token is not None
    assert settings_result.chat_token.get_secret_value() == CHAT_TOKEN
    assert settings_result.notificator_token.get_secret_value() == NOTIFICATOR_TOKEN
    shown = repr(settings_result)
    assert CHAT_TOKEN not in shown
    assert NOTIFICATOR_TOKEN not in shown


@when("виконується команда bootstrap користувачів")
def run_bootstrap(portal: BlockingPortal) -> None:
    portal.call(provision_users, Settings())


REGISTERED_ID = "00000000-0000-0000-0000-0000000000aa"


@given(parsers.parse('людина "{chat_id}" з імʼям "{name}" уже зареєстрована з чату'))
def registered(
    portal: BlockingPortal, engine: AsyncEngine, chat_id: str, name: str
) -> None:
    register_person(portal, engine, chat_id, REGISTERED_ID, name)


@then(
    parsers.parse(
        'в telegram_users людина "{chat_id}" прив\'язана до користувача з роллю "{role}"'
    )
)
def bound(portal: BlockingPortal, engine: AsyncEngine, chat_id: str, role: str) -> None:
    people = telegram_people(portal, engine)
    assert [(p[0], p[3]) for p in people] == [(chat_id, role)]


@then(
    parsers.parse(
        'в telegram_users людина "{chat_id}" лишилась тим самим користувачем '
        '"{name}" з роллю "{role}"'
    )
)
def same_person(
    portal: BlockingPortal, engine: AsyncEngine, chat_id: str, name: str, role: str
) -> None:
    assert telegram_people(portal, engine) == [(chat_id, REGISTERED_ID, name, role)]
