"""BDD: use case-и на справжньому Postgres (testcontainers, потрібен Docker). Мережа — лише до нього."""

import os
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path

import anyio
import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from testcontainers.community.postgres import PostgresContainer

from application.settings.desk import SettingsDesk
from application.setup.wizard import SetupError
from domain.settings.values import TRACKERS_OFF
from infrastructure.db.engine import create_engine
from infrastructure.db.migrate import upgrade
from infrastructure.db.schema import metadata
from infrastructure.db.unit_of_work import unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.core_conftest import clock, ids, portal
from tests.support.isolation import deny_network_except
from tests.support.setup import Session

__all__ = ["clock", "ids", "portal"]

POSTGRES_IMAGE = "postgres:18.6-trixie"  # той самий тег, що в infra/compose.yaml


async def _migrate(url: str) -> None:
    engine = create_engine(url)
    try:
        await upgrade(engine)
    finally:
        await engine.dispose()


@pytest.fixture(scope="session")
def postgres() -> Iterator[PostgresContainer]:
    pg = PostgresContainer(POSTGRES_IMAGE, driver="psycopg")
    # Де випадкові порти контейнерів недосяжні (rootless-середовище), задай фіксований.
    if fixed_port := os.environ.get("TEST_POSTGRES_PORT"):
        pg.with_bind_ports(5432, int(fixed_port))
    with pg:
        yield pg


@pytest.fixture(scope="session")
def database_url(postgres: PostgresContainer) -> str:
    """Один Postgres на прогін, схема — до head."""
    url = postgres.get_connection_url()
    anyio.run(_migrate, url)
    return url


@pytest.fixture(autouse=True)
def _network_only_to_postgres(
    monkeypatch: pytest.MonkeyPatch, postgres: PostgresContainer
) -> Iterator[None]:
    host = postgres.get_container_host_ip()
    port = int(postgres.get_exposed_port(5432))
    with deny_network_except(monkeypatch, host, port):
        yield


@pytest.fixture
def engine(portal: BlockingPortal, database_url: str) -> Iterator[AsyncEngine]:
    """Engine живе в event loop порталу: створення, запити й dispose — через `portal.call`."""
    engine = create_engine(database_url)
    yield engine
    portal.call(engine.dispose)


@pytest.fixture(autouse=True)
def _empty_tables(portal: BlockingPortal, engine: AsyncEngine) -> None:
    """Перед кожним сценарієм таблиці порожні; дані створює крок `Дано`.

    Окрім `viewers`: акаунт «Спільний» створює міграція, як і в справжній базі, тож він є завжди.
    """
    tables = ", ".join(
        table.name for table in metadata.sorted_tables if table.name != "viewers"
    )
    if not tables:
        return

    async def truncate() -> None:
        async with engine.begin() as conn:
            await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))

    portal.call(truncate)


@pytest.fixture
def scratch_url(portal: BlockingPortal, engine: AsyncEngine) -> Iterator[str]:
    """Окрема порожня база на тому ж сервері — для сценаріїв, що ганяють міграції туди-назад."""
    admin = engine.execution_options(isolation_level="AUTOCOMMIT")

    async def execute(sql: str) -> None:
        async with admin.connect() as conn:
            await conn.execute(text(sql))

    portal.call(execute, "CREATE DATABASE scratch")
    yield engine.url.set(database="scratch").render_as_string(hide_password=False)
    portal.call(execute, "DROP DATABASE scratch WITH (FORCE)")


@pytest.fixture
def new_queue(engine: AsyncEngine, clock: FakeClock) -> Callable[[], PostgresJobQueue]:
    """Нова черга на тому ж engine: кожен «воркер» сценарію має власний екземпляр."""
    return lambda: PostgresJobQueue(engine, clock)


@pytest.fixture
def queue(new_queue: Callable[[], PostgresJobQueue]) -> PostgresJobQueue:
    return new_queue()


@given(parsers.parse("минає {amount:d} {unit}"))
@when(parsers.parse("минає {amount:d} {unit}"))
def time_passes(clock: FakeClock, amount: int, unit: str) -> None:
    units = {
        "секунд": "seconds",
        "хвилина": "minutes",
        "хвилини": "minutes",
        "хвилин": "minutes",
        "година": "hours",
        "доба": "days",
    }
    clock.advance(timedelta(**{units[unit]: amount}))


# Спільне для сценаріїв майстра `slate setup` (features/setup_*.feature).
@pytest.fixture
def session(tmp_path: Path) -> Session:
    return Session(env_path=tmp_path / "etc" / "slate" / "slate.env")


@given(parsers.parse('у файлі налаштувань "{text}"'))
def env_has(session: Session, text: str) -> None:
    session.env_path.parent.mkdir(parents=True, exist_ok=True)
    session.env_path.write_text(text.replace("\\n", "\n") + "\n")
    session.env_path.chmod(0o600)


@given(parsers.parse('на питання "{key}" відповідь "{value}"'))
def give_answer(session: Session, key: str, value: str) -> None:
    session.answers[key] = {"так": True, "ні": False}.get(value, value)


@then(parsers.parse('у виводі майстра немає "{text}"'))
def output_lacks(session: Session, text: str) -> None:
    assert not any(text in line for line in session.output)


@then(parsers.parse('у виводі майстра є "{text}"'))
def output_has(session: Session, text: str) -> None:
    assert any(text in line for line in session.output)


@then(parsers.parse('майстер зупинився з помилкою про питання "{key}"'))
def stopped_on_question(session: Session, key: str) -> None:
    assert isinstance(session.error, SetupError)
    assert key in str(session.error)


@given(parsers.parse('на питання "{key}" порожня відповідь'))
def give_empty_answer(session: Session, key: str) -> None:
    session.answers[key] = ""


@given(parsers.parse('на питання "{key}" відповіді {values}'))
def give_answers(session: Session, key: str, values: str) -> None:
    """Кілька спроб підряд: `"перша", "друга"`."""
    session.answers[key] = [item.strip().strip('"') for item in values.split(",")]


@then(parsers.parse('у файлі налаштувань "{key}" дорівнює "{value}"'))
def env_equals(session: Session, key: str, value: str) -> None:
    assert session.error is None, session.error
    values = session.settings.read()
    assert key in values, f"у файлі налаштувань нема {key}"
    assert values[key] == value


@then(parsers.parse('в базі налаштувань "{key}" дорівнює "{value}"'))
def database_equals(session: Session, key: str, value: str) -> None:
    assert session.error is None, session.error
    assert session.database.values.get(key) == value


@then(parsers.parse('у файлі налаштувань немає "{key}"'))
def env_lacks(session: Session, key: str) -> None:
    assert key not in session.settings.read()


@then(parsers.parse('у файлі налаштувань "{key}" порожній'))
def env_empty_value(session: Session, key: str) -> None:
    assert session.error is None, session.error
    assert session.settings.read()[key] == ""


def _desk(engine: AsyncEngine, clock: FakeClock) -> SettingsDesk:
    return SettingsDesk(uow=unit_of_work_factory(engine), clock=clock)


@given(parsers.parse('трекер "{name}" вимкнено'))
@when(parsers.parse('трекер "{name}" вимкнено'))
def tracker_off(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, name: str
) -> None:
    desk = _desk(engine, clock)

    async def run() -> None:
        off = (await desk.current()).disabled_trackers
        await desk.change({TRACKERS_OFF: sorted({*off, name})})

    portal.call(run)


@given(parsers.parse('трекер "{name}" знову ввімкнено'))
def tracker_on(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, name: str
) -> None:
    desk = _desk(engine, clock)

    async def run() -> None:
        off = (await desk.current()).disabled_trackers
        await desk.change({TRACKERS_OFF: sorted(off - {name})})

    portal.call(run)
