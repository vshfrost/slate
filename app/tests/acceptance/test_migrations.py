"""Кроки для features/migrations.feature."""

from collections.abc import Awaitable, Callable
from typing import Any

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


@given("міграції накочено до head")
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


def _on_scratch(
    portal: BlockingPortal, url: str, work: Callable[[AsyncEngine], Awaitable[object]]
) -> Any:
    async def run() -> object:
        scratch = create_engine(url)
        try:
            return await work(scratch)
        finally:
            await scratch.dispose()

    return portal.call(run)


def _rows(portal: BlockingPortal, url: str, sql: str, **params: str) -> list[Any]:
    async def work(scratch: AsyncEngine) -> list[Any]:
        async with scratch.connect() as conn:
            return [tuple(row) for row in await conn.execute(text(sql), params)]

    rows: list[Any] = _on_scratch(portal, url, work)
    return rows


@given(parsers.parse("міграції накочено до {revision:d}"))
def migrated_to(portal: BlockingPortal, scratch_url: str, revision: int) -> None:
    _on_scratch(portal, scratch_url, lambda s: upgrade(s, f"{revision:04d}"))


@when(parsers.parse("міграції відкочено з head до {revision:d}"))
def migrated_back(portal: BlockingPortal, scratch_url: str, revision: int) -> None:
    _on_scratch(portal, scratch_url, lambda s: downgrade(s, f"{revision:04d}"))


@given(
    parsers.re(
        r'в старій схемі є людина "(?P<chat_id>[^"]*)" з id "(?P<user_id>[^"]*)", '
        r'роллю "(?P<role>[^"]*)" та імʼям "(?P<name>[^"]*)"'
    )
)
def old_person(
    portal: BlockingPortal,
    scratch_url: str,
    chat_id: str,
    user_id: str,
    role: str,
    name: str,
) -> None:
    async def work(scratch: AsyncEngine) -> None:
        async with scratch.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO users (id, chat_user_id, role, name) "
                    "VALUES (:id, :chat_id, :role, :name)"
                ),
                {"id": user_id, "chat_id": chat_id, "role": role, "name": name},
            )

    _on_scratch(portal, scratch_url, work)


@then(
    parsers.re(
        r'в telegram_users є "(?P<chat_id>[^"]*)" з user_id "(?P<user_id>[^"]*)" '
        r'та імʼям "(?P<name>[^"]*)"'
    )
)
def moved(
    portal: BlockingPortal, scratch_url: str, chat_id: str, user_id: str, name: str
) -> None:
    [(found,)] = _rows(
        portal, scratch_url, "SELECT to_regclass('telegram_users')::text"
    )
    assert found, "таблиці telegram_users нема"
    rows = _rows(
        portal,
        scratch_url,
        "SELECT user_id::text, name FROM telegram_users WHERE chat_user_id = :c",
        c=chat_id,
    )
    assert rows == [(user_id, name)]


@then(parsers.parse('в таблиці users лишились колонки "{columns}"'))
def users_columns(portal: BlockingPortal, scratch_url: str, columns: str) -> None:
    rows = _rows(
        portal,
        scratch_url,
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'users' ORDER BY column_name",
    )
    assert [name for (name,) in rows] == columns.split(", ")


@then(
    parsers.parse(
        'в старій схемі людина "{chat_id}" має id "{user_id}" та імʼя "{name}"'
    )
)
def restored(
    portal: BlockingPortal, scratch_url: str, chat_id: str, user_id: str, name: str
) -> None:
    rows = _rows(
        portal,
        scratch_url,
        "SELECT id::text, name FROM users WHERE chat_user_id = :c",
        c=chat_id,
    )
    assert rows == [(user_id, name)]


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


@given("в старій схемі є пошук")
def old_search(portal: BlockingPortal, scratch_url: str) -> None:
    _execute(
        portal,
        scratch_url,
        "INSERT INTO searches (id, created_at, query, message_id, data) "
        "VALUES ('00000000-0000-0000-0000-0000000000b1', now(), 'Дюна', 'm1', '{}')",
    )


def _execute(portal: BlockingPortal, url: str, sql: str) -> None:
    async def work(scratch: AsyncEngine) -> None:
        async with scratch.begin() as conn:
            await conn.execute(text(sql))

    _on_scratch(portal, url, work)


@then(parsers.parse("в таблиці {table} {count:d} рядок без автора"))
def without_author(
    portal: BlockingPortal, scratch_url: str, table: str, count: int
) -> None:
    columns = _rows(
        portal,
        scratch_url,
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = :t AND column_name = 'user_id'",
        t=table,
    )
    assert columns == [("user_id",)], f"у {table} нема колонки user_id"
    # Назва таблиці — лише зі сценарію.
    sql = f"SELECT count(*), count(user_id) FROM {table}"  # noqa: S608
    assert _rows(portal, scratch_url, sql) == [(count, 0)]


@given("в старій схемі є запис листа очікування")
def old_wait(portal: BlockingPortal, scratch_url: str) -> None:
    _execute(
        portal,
        scratch_url,
        "INSERT INTO waitlist (id, kind, tmdb_id, season, ua, en, year, added_at) "
        "VALUES ('00000000-0000-0000-0000-0000000000c1', 'movie', 11, NULL, "
        "'Дюна', 'Dune', 2021, now())",
    )


@given(
    parsers.re(
        r'в старій схемі є перегляд "(?P<title>[^"]*)" з нотаткою "(?P<note>[^"]*)" '
        r'на "(?P<at>[^"]*)"'
    )
)
def old_view(
    portal: BlockingPortal, scratch_url: str, title: str, note: str, at: str
) -> None:
    async def work(scratch: AsyncEngine) -> None:
        async with scratch.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO views (id, user_id, title, quality, tracker, "
                    "info_hash, watched_at, note) VALUES (gen_random_uuid(), "
                    "gen_random_uuid(), :title, '1080p', 'Toloka', :hash, "
                    "CAST(:at AS timestamptz), :note)"
                ),
                {
                    "title": title,
                    "hash": "0" * 40,
                    "at": f"{at}+00",
                    "note": note,
                },
            )

    _on_scratch(portal, scratch_url, work)


@then(parsers.parse("в новій історії записів: {count:d}"))
def played_count(portal: BlockingPortal, scratch_url: str, count: int) -> None:
    assert _rows(portal, scratch_url, "SELECT count(*) FROM played") == [(count,)]


@then(
    parsers.re(
        r'в новій історії є запис "(?P<title>[^"]*)" з нотаткою "(?P<note>[^"]*)" '
        r'на "(?P<at>[^"]*)"'
    )
)
def played_has(
    portal: BlockingPortal, scratch_url: str, title: str, note: str, at: str
) -> None:
    rows = _rows(
        portal,
        scratch_url,
        "SELECT note, to_char(played_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI') "
        "FROM played WHERE title = :t",
        t=title,
    )
    assert rows == [(note, at)]


@then(parsers.parse("в таблиці views лишилось {count:d} записи"))
def views_left(portal: BlockingPortal, scratch_url: str, count: int) -> None:
    assert _rows(portal, scratch_url, "SELECT count(*) FROM views") == [(count,)]


@given(
    parsers.re(
        r'в старій схемі є переглянутий "(?P<title>[^"]*)" з нотаткою "(?P<note>[^"]*)" '
        r'на "(?P<at>[^"]*)"'
    )
)
def old_played(
    portal: BlockingPortal, scratch_url: str, title: str, note: str, at: str
) -> None:
    async def work(scratch: AsyncEngine) -> None:
        async with scratch.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO played (id, key, kind, title, played_at, note) "
                    "VALUES (gen_random_uuid(), :title, 'movie', :title, "
                    "CAST(:at AS timestamptz), :note)"
                ),
                {"title": title, "at": f"{at}+00", "note": note},
            )

    _on_scratch(portal, scratch_url, work)


@then(parsers.parse("в таблиці played {count:d} запис без того, хто додав"))
def played_without_author(portal: BlockingPortal, scratch_url: str, count: int) -> None:
    columns = _rows(
        portal,
        scratch_url,
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'played' AND column_name = 'added_by'",
    )
    assert columns == [("added_by",)], "у played нема колонки added_by"
    sql = "SELECT count(*), count(added_by) FROM played"
    assert _rows(portal, scratch_url, sql) == [(count, 0)]


@then(
    parsers.re(
        r'в таблиці views запис "(?P<title>[^"]*)" має невідомі дані роздачі й файлу$'
    )
)
def view_unknown_fields(portal: BlockingPortal, scratch_url: str, title: str) -> None:
    rows = _rows(
        portal, scratch_url, "SELECT to_jsonb(v) FROM views v WHERE title = :t", t=title
    )
    assert len(rows) == 1
    entry = rows[0][0]
    fields = (
        "original_title",
        "release_size",
        "seeders",
        "leechers",
        "advice",
        "check_verdict",
        "file",
    )
    assert {key: entry.get(key, "нема колонки") for key in fields} == dict.fromkeys(
        fields
    )


@then("є таблиця творів, а views і played мають посилання на твір")
def works_exist(portal: BlockingPortal, scratch_url: str) -> None:
    async def work(scratch: AsyncEngine) -> dict[str, list[str]]:
        async with scratch.connect() as conn:
            return await conn.run_sync(
                lambda c: {
                    "tables": _tables(c),
                    "views": [x["name"] for x in inspect(c).get_columns("views")],
                    "played": [x["name"] for x in inspect(c).get_columns("played")],
                }
            )

    found = _on_scratch(portal, scratch_url, work)
    assert "works" in found["tables"]
    assert "work_id" in found["views"]
    assert "work_id" in found["played"]
