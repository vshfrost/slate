"""Кроки для features/unit_of_work.feature."""

from collections.abc import Iterator

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory

scenarios("features/unit_of_work.feature")


class Boom(Exception):
    pass


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@given(
    parsers.parse('таблиця "{table}" з колонкою "{column}"'),
    target_fixture="probe_table",
)
def probe_table(
    portal: BlockingPortal, engine: AsyncEngine, table: str, column: str
) -> Iterator[str]:
    async def execute(sql: str) -> None:
        async with engine.begin() as conn:
            await conn.execute(text(sql))

    portal.call(execute, f"CREATE TABLE {table} ({column} text NOT NULL)")
    yield table
    portal.call(execute, f"DROP TABLE {table}")


async def _insert(
    uow: UnitOfWorkFactory, table: str, value: str, *, commit: bool, fail: bool
) -> None:
    async with uow() as tx:
        await tx.session.execute(
            text(f"INSERT INTO {table} (value) VALUES (:value)"),  # noqa: S608
            {"value": value},
        )
        if fail:
            raise Boom
        if commit:
            await tx.commit()


@when(parsers.parse('use case додає "{value}" і робить commit'))
def insert_and_commit(
    portal: BlockingPortal, uow: UnitOfWorkFactory, probe_table: str, value: str
) -> None:
    portal.call(lambda: _insert(uow, probe_table, value, commit=True, fail=False))


@when(parsers.parse('use case додає "{value}" без commit'))
def insert_without_commit(
    portal: BlockingPortal, uow: UnitOfWorkFactory, probe_table: str, value: str
) -> None:
    portal.call(lambda: _insert(uow, probe_table, value, commit=False, fail=False))


@when(parsers.parse('use case додає "{value}" і падає з помилкою'))
def insert_and_fail(
    portal: BlockingPortal, uow: UnitOfWorkFactory, probe_table: str, value: str
) -> None:
    with pytest.raises(Boom):
        portal.call(lambda: _insert(uow, probe_table, value, commit=True, fail=True))


async def _values(uow: UnitOfWorkFactory, table: str) -> list[str]:
    async with uow() as tx:
        rows = await tx.session.execute(
            text(f"SELECT value FROM {table} ORDER BY value")  # noqa: S608
        )
        return list(rows.scalars())


@then(parsers.parse("в таблиці значення: {values}"))
def table_has(
    portal: BlockingPortal, uow: UnitOfWorkFactory, probe_table: str, values: str
) -> None:
    expected = [v.strip().strip('"') for v in values.split(",")]
    assert portal.call(_values, uow, probe_table) == expected


@then("в таблиці немає значень")
def table_is_empty(
    portal: BlockingPortal, uow: UnitOfWorkFactory, probe_table: str
) -> None:
    assert portal.call(_values, uow, probe_table) == []


@when(parsers.parse('код бере сесію поза "{block}"'), target_fixture="failure")
def session_outside_block(uow: UnitOfWorkFactory, block: str) -> RuntimeError:
    assert block == "async with"
    with pytest.raises(RuntimeError) as caught:
        _ = uow().session
    return caught.value


@then(parsers.parse('помилка вказує на "{fragment}"'))
def failure_mentions(failure: Exception, fragment: str) -> None:
    assert fragment in str(failure)
