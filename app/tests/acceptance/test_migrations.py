"""Кроки для features/migrations.feature."""

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import Connection, inspect, text
from sqlalchemy.ext.asyncio import AsyncEngine

from bootstrap.migrate import main as migrate_main
from infrastructure.db.engine import create_engine
from infrastructure.db.migrate import alembic_config, downgrade, heads, upgrade
from infrastructure.db.schema import metadata

scenarios("features/migrations.feature")


def _tables(conn: Connection) -> list[str]:
    return sorted(inspect(conn).get_table_names())


def _version(conn: Connection) -> str | None:
    return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()


@pytest.fixture
def seen() -> dict[str, object]:
    """Що крок `Коли` побачив: Тоді-кроки читають звідси."""
    return {}


@when("читаємо голови міграцій")
def read_heads(seen: dict[str, object]) -> None:
    seen["heads"] = heads()


@then("голова одна")
def single_head(seen: dict[str, object]) -> None:
    # Дві голови = дві паралельні гілки з міграціями: перед merge одну треба перешити.
    assert len(heads()) == 1, f"кілька голів Alembic: {seen['heads']}"


@when("порівнюємо схему бази з моделями", target_fixture="diff")
def compare_schema(portal: BlockingPortal, engine: AsyncEngine) -> list[object]:
    def diff(conn: Connection) -> list[object]:
        return list(compare_metadata(MigrationContext.configure(conn), metadata))

    async def run() -> list[object]:
        async with engine.connect() as conn:
            return await conn.run_sync(diff)

    return portal.call(run)


@then("розбіжностей нема")
def no_diff(diff: list[object]) -> None:
    assert diff == []


@given("окрема порожня база")
def scratch_database(scratch_url: str) -> None:
    assert scratch_url


@when(parsers.parse("міграції відкочено до {revision}"))
def migrate_down(portal: BlockingPortal, scratch_url: str, revision: str) -> None:
    async def run() -> None:
        scratch = create_engine(scratch_url)
        try:
            await upgrade(scratch)
            await downgrade(scratch, revision)
        finally:
            await scratch.dispose()

    portal.call(run)


@then(parsers.parse('в базі лише таблиця "{table}" без версії'))
def only_version_table(portal: BlockingPortal, scratch_url: str, table: str) -> None:
    async def run() -> tuple[list[str], str | None]:
        scratch = create_engine(scratch_url)
        try:
            async with scratch.connect() as conn:
                return await conn.run_sync(_tables), await conn.run_sync(_version)
        finally:
            await scratch.dispose()

    assert portal.call(run) == ([table], None)


@when("міграції накочено до head")
def migrate_up(portal: BlockingPortal, scratch_url: str) -> None:
    async def run() -> None:
        scratch = create_engine(scratch_url)
        try:
            await upgrade(scratch)
        finally:
            await scratch.dispose()

    portal.call(run)


@given("адреса цієї бази задана в оточенні")
def scratch_in_environment(monkeypatch: pytest.MonkeyPatch, scratch_url: str) -> None:
    monkeypatch.setenv("SLATE_DATABASE_URL", scratch_url)


@when("запускаємо міграції через bootstrap")
def migrate_via_bootstrap() -> None:
    migrate_main()


@then("версія в базі дорівнює голові міграцій")
def version_is_head(portal: BlockingPortal, scratch_url: str) -> None:
    async def run() -> str | None:
        scratch = create_engine(scratch_url)
        try:
            async with scratch.connect() as conn:
                return await conn.run_sync(_version)
        finally:
            await scratch.dispose()

    assert portal.call(run) == heads()[0]


@when("запускаємо alembic upgrade без з'єднання", target_fixture="failure")
def alembic_without_connection() -> RuntimeError:
    # Як `alembic upgrade head` з CLI: з'єднання не передано, оточення env.py не читає.
    with pytest.raises(RuntimeError) as caught:
        command.upgrade(alembic_config(), "head")
    return caught.value


@then(parsers.parse('помилка вказує на "{fragment}"'))
def failure_mentions(failure: Exception, fragment: str) -> None:
    assert fragment in str(failure)
