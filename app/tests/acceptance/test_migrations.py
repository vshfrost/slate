"""Кроки для features/migrations.feature."""

import json
import re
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

scenarios("features/migrations.feature", "features/stream_replace_existing.feature")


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


def _execute(portal: BlockingPortal, url: str, sql: str, **params: str) -> None:
    async def work(scratch: AsyncEngine) -> None:
        async with scratch.begin() as conn:
            await conn.execute(text(sql), params)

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


@given(
    parsers.re(r'в старій схемі є твір "(?P<title>[^"]*)" з id "(?P<work_id>[^"]*)"$')
)
def old_work(
    portal: BlockingPortal, scratch_url: str, title: str, work_id: str
) -> None:
    async def work(scratch: AsyncEngine) -> None:
        async with scratch.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO works (id, kind, title) VALUES (:id, 'movie', :title)"
                ),
                {"id": work_id, "title": title},
            )

    _on_scratch(portal, scratch_url, work)


def _old_played(portal: BlockingPortal, url: str, **values: str | int | None) -> None:
    async def work(scratch: AsyncEngine) -> None:
        async with scratch.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO played (id, key, kind, title, season, played_at, note, work_id) "
                    "VALUES (gen_random_uuid(), :key, :kind, :title, :season, "
                    "CAST(:at AS timestamptz), :note, CAST(:work_id AS uuid))"
                ),
                values,
            )

    _on_scratch(portal, url, work)


@given(
    parsers.re(
        r'в старій схемі є запис переглянутого "(?P<key>[^"]*)" у творі "(?P<work_id>[^"]*)" '
        r'з нотаткою "(?P<note>[^"]*)" на "(?P<at>[^"]*)"$'
    )
)
def old_played_in_work(
    portal: BlockingPortal,
    scratch_url: str,
    key: str,
    work_id: str,
    note: str,
    at: str,
) -> None:
    _old_played(
        portal,
        scratch_url,
        key=key,
        kind="movie",
        title="Дюна",
        season=None,
        at=f"{at}+00",
        note=note,
        work_id=work_id,
    )


@given(
    parsers.re(
        r'в старій схемі є запис переглянутого без твору "(?P<title>[^"]*)" сезон (?P<season>\d+) '
        r'з нотаткою "(?P<note>[^"]*)" на "(?P<at>[^"]*)"$'
    )
)
def old_played_unlinked(
    portal: BlockingPortal,
    scratch_url: str,
    title: str,
    season: str,
    note: str,
    at: str,
) -> None:
    number = int(season)
    _old_played(
        portal,
        scratch_url,
        key=f"{title}|{season}|{at}",
        kind="season" if number else "movie",
        title=title,
        season=number or None,
        at=f"{at}+00",
        note=note,
        work_id=None,
    )


@then(
    parsers.re(
        r'нотатка тайтла за ключем "(?P<key>[^"]*)" — (?P<parts>"[^"]*"(?:, "[^"]*")*)$'
    )
)
def merged_note(portal: BlockingPortal, scratch_url: str, key: str, parts: str) -> None:
    exists = _rows(portal, scratch_url, "SELECT to_regclass('title_notes')")
    assert exists[0][0] is not None, "таблиці title_notes нема"
    texts = re.findall(r'"([^"]*)"', parts)
    found = _rows(
        portal, scratch_url, "SELECT note FROM title_notes WHERE key = :k", k=key
    )
    assert found == [("\n\n".join(texts),)]


@then(parsers.parse("нотаток тайтлів: {count:d}"))
def notes_count(portal: BlockingPortal, scratch_url: str, count: int) -> None:
    exists = _rows(portal, scratch_url, "SELECT to_regclass('title_notes')")
    assert exists[0][0] is not None, "таблиці title_notes нема"
    assert _rows(portal, scratch_url, "SELECT count(*) FROM title_notes") == [(count,)]


@then(
    parsers.re(r'в таблиці played нотатки записів "(?P<title>[^"]*)": (?P<parts>.+)$')
)
def played_notes_kept(
    portal: BlockingPortal, scratch_url: str, title: str, parts: str
) -> None:
    texts = re.findall(r'"([^"]*)"', parts)
    found = _rows(
        portal,
        scratch_url,
        "SELECT note FROM played WHERE title = :t ORDER BY played_at",
        t=title,
    )
    assert [row[0] for row in found] == texts


@given(parsers.parse('в старій схемі є твір "{name}" типу "{kind}"'))
def old_work_of_kind(
    portal: BlockingPortal, scratch_url: str, name: str, kind: str
) -> None:
    async def work(scratch: AsyncEngine) -> None:
        async with scratch.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO works (id, kind, title, tmdb_id) "
                    "VALUES (gen_random_uuid(), :kind, :name, "
                    "(SELECT count(*) + 1 FROM works))"
                ),
                {"kind": kind, "name": name},
            )

    _on_scratch(portal, scratch_url, work)


def _old_addition(
    portal: BlockingPortal,
    url: str,
    *,
    title: str,
    work: str | None,
    at: str,
    downloaded: bool,
    series: bool,
) -> None:
    async def run(scratch: AsyncEngine) -> None:
        async with scratch.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO views (id, user_id, title, quality, tracker, "
                    "info_hash, watched_at, downloaded, series, work_id) "
                    "VALUES (gen_random_uuid(), gen_random_uuid(), :title, '1080p', "
                    "'Toloka', md5(:title), CAST(:at AS timestamptz), :downloaded, "
                    ":series, (SELECT id FROM works WHERE title = :work))"
                ),
                {
                    "title": title,
                    "work": work,
                    "at": f"{at}+00",
                    "downloaded": downloaded,
                    "series": series,
                },
            )

    _on_scratch(portal, url, run)


@given(parsers.parse('в старій схемі є стрім "{title}" твору "{work}" на "{at}"'))
def old_stream(
    portal: BlockingPortal, scratch_url: str, title: str, work: str, at: str
) -> None:
    _old_addition(
        portal,
        scratch_url,
        title=title,
        work=work,
        at=at,
        downloaded=False,
        series=False,
    )


@given(parsers.parse('в старій схемі є стрім "{title}" без твору на "{at}"'))
def old_stream_without_work(
    portal: BlockingPortal, scratch_url: str, title: str, at: str
) -> None:
    _old_addition(
        portal,
        scratch_url,
        title=title,
        work=None,
        at=at,
        downloaded=False,
        series=False,
    )


@given(
    parsers.parse('в старій схемі є стрім серіалу "{title}" твору "{work}" на "{at}"')
)
def old_series_stream(
    portal: BlockingPortal, scratch_url: str, title: str, work: str, at: str
) -> None:
    _old_addition(
        portal,
        scratch_url,
        title=title,
        work=work,
        at=at,
        downloaded=False,
        series=True,
    )


@given(parsers.parse('в старій схемі є скачування "{title}" твору "{work}" на "{at}"'))
def old_download(
    portal: BlockingPortal, scratch_url: str, title: str, work: str, at: str
) -> None:
    _old_addition(
        portal,
        scratch_url,
        title=title,
        work=work,
        at=at,
        downloaded=True,
        series=False,
    )


def _titles(portal: BlockingPortal, url: str, replaced: bool) -> list[str]:
    # `to_jsonb`: до міграції колонки нема, і запис просто не має позначки.
    rows = _rows(
        portal,
        url,
        "SELECT title FROM views "
        "WHERE (to_jsonb(views) ->> 'replaced_at' IS NOT NULL) = (:replaced = 'yes') "
        "ORDER BY title",
        replaced="yes" if replaced else "no",
    )
    return [row[0] for row in rows]


@then(parsers.re(r"замінені записи: (?P<titles>.+)$"))
def replaced_views(portal: BlockingPortal, scratch_url: str, titles: str) -> None:
    assert _titles(portal, scratch_url, True) == sorted(
        re.findall(r'"([^"]*)"', titles)
    )


@then(parsers.re(r"незамінені записи: (?P<titles>.+)$"))
def kept_views(portal: BlockingPortal, scratch_url: str, titles: str) -> None:
    assert _titles(portal, scratch_url, False) == sorted(
        re.findall(r'"([^"]*)"', titles)
    )


@then(
    parsers.parse('в таблиці played_versions {count:d} перегляд без версії на "{at}"')
)
def unknown_version_plays(
    portal: BlockingPortal, scratch_url: str, count: int, at: str
) -> None:
    exists = _rows(portal, scratch_url, "SELECT to_regclass('played_versions')")
    assert exists[0][0] is not None, "таблиці played_versions нема"
    found = _rows(
        portal,
        scratch_url,
        "SELECT count(*) FROM played_versions "
        "WHERE info_hash IS NULL AND played_at = CAST(:at AS timestamptz)",
        at=f"{at}+00",
    )
    assert found == [(count,)]
    assert _rows(portal, scratch_url, "SELECT count(*) FROM played_versions") == [
        (count,)
    ]


@given(parsers.parse('в старій схемі є стрім "{title}" з Telegram на "{at}"'))
def old_telegram_stream(
    portal: BlockingPortal, scratch_url: str, title: str, at: str
) -> None:
    _old_addition(
        portal,
        scratch_url,
        title=title,
        work=None,
        at=at,
        downloaded=False,
        series=False,
    )
    _execute(portal, scratch_url, "UPDATE views SET channel = 'telegram'")


@then("усі записи журналу вважаються відкритими")
def all_views_opened(portal: BlockingPortal, scratch_url: str) -> None:
    columns = _rows(
        portal,
        scratch_url,
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'views' AND column_name = 'opened_at'",
    )
    assert columns, "колонки views.opened_at нема"
    assert _rows(
        portal, scratch_url, "SELECT count(*) FROM views WHERE opened_at IS NULL"
    ) == [(0,)]
    assert _rows(portal, scratch_url, "SELECT count(*) FROM views") == [(1,)]


@given('в старій схемі є стеження за сезоном "Дюна"')
def old_watch(portal: BlockingPortal, scratch_url: str) -> None:
    _execute(
        portal,
        scratch_url,
        "INSERT INTO series_watches (id, info_hash, release_title, torrent_url, name, "
        "year, season, have, total, added_at, changed_at, fresh, indexer) VALUES "
        "(gen_random_uuid(), 'abc', 'Дюна S01', 'https://t/1.torrent', 'Дюна', "
        "2024, 1, 2, 10, now(), now(), '[]', 'Toloka')",
    )


@then('стеження за сезоном "Дюна" ввімкнене стрім без причини вимкнення')
def watch_stays_enabled(portal: BlockingPortal, scratch_url: str) -> None:
    assert _rows(
        portal,
        scratch_url,
        "SELECT enabled, downloaded, off_reason FROM series_watches",
    ) == [(True, False, "")]


@then("у журналі нема даних про серії роздач")
def no_series_data(portal: BlockingPortal, scratch_url: str) -> None:
    assert _rows(
        portal,
        scratch_url,
        "SELECT count(*) FROM views WHERE series_season IS NOT NULL "
        "OR update_url IS NOT NULL OR watch_block IS NOT NULL",
    ) == [(0,)]


@then("таблиця series_watches не має колонки enabled")
def no_enabled_column(portal: BlockingPortal, scratch_url: str) -> None:
    assert (
        _rows(
            portal,
            scratch_url,
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'series_watches' AND column_name = 'enabled'",
        )
        == []
    )


@given(
    parsers.parse(
        'в старій схемі налаштування: мови "{languages}", найнижча якість "{quality}", екранки "{screeners}"'
    )
)
def old_wait_settings(
    portal: BlockingPortal,
    scratch_url: str,
    languages: str,
    quality: str,
    screeners: str,
) -> None:
    _execute(
        portal,
        scratch_url,
        "INSERT INTO settings (key, value) VALUES "
        "('languages', CAST(:languages AS jsonb)), "
        "('min_quality', CAST(:quality AS jsonb)), "
        "('screeners', CAST(:screeners AS jsonb))",
        languages=json.dumps([code.strip() for code in languages.split(",")]),
        quality=json.dumps(quality),
        screeners=json.dumps(screeners == "так"),
    )


@given(parsers.parse('в старій схемі є запис листа "{title}" сезон {season:d}'))
def old_wait_entry(
    portal: BlockingPortal, scratch_url: str, title: str, season: int
) -> None:
    _execute(
        portal,
        scratch_url,
        "INSERT INTO waitlist (id, kind, tmdb_id, season, ua, en, year, added_at) VALUES "
        "(gen_random_uuid(), 'tv', 90000, CAST(:season AS integer), :title, :title, 2024, now())",
        season=str(season),
        title=title,
    )


def _words(text: str) -> list[str]:
    return [word.strip() for word in text.split(",") if word.strip()]


@then(
    parsers.parse(
        'запис листа "{title}" має умови: роздільність "{resolutions}", діапазон "{ranges}", '
        'джерело "{sources}", мови "{languages}", автододавання "{auto_add}"'
    )
)
def wait_entry_conditions(
    portal: BlockingPortal,
    scratch_url: str,
    title: str,
    resolutions: str,
    ranges: str,
    sources: str,
    languages: str,
    auto_add: str,
) -> None:
    assert _rows(
        portal,
        scratch_url,
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'waitlist' AND column_name = 'conditions'",
    ) == [(1,)], "у таблиці waitlist нема колонки conditions"
    rows = _rows(
        portal,
        scratch_url,
        "SELECT conditions FROM waitlist WHERE ua = :title",
        title=title,
    )
    assert len(rows) == 1
    assert rows[0][0] == {
        "resolutions": _words(resolutions),
        "ranges": _words(ranges),
        "sources": _words(sources),
        "languages": _words(languages),
        "auto_add": auto_add == "так",
    }


@then(parsers.parse('версія запису листа "{title}" нульова'))
def wait_entry_version(portal: BlockingPortal, scratch_url: str, title: str) -> None:
    assert _rows(
        portal,
        scratch_url,
        "SELECT version FROM waitlist WHERE ua = :title",
        title=title,
    ) == [(0,)]


@then(parsers.parse('в листі лишився запис "{title}" без колонки умов'))
def wait_entry_kept(portal: BlockingPortal, scratch_url: str, title: str) -> None:
    assert _rows(
        portal,
        scratch_url,
        "SELECT count(*) FROM waitlist WHERE ua = :title",
        title=title,
    ) == [(1,)]
    assert (
        _rows(
            portal,
            scratch_url,
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'waitlist' AND column_name = 'conditions'",
        )
        == []
    )


@then("в таблиці waitlist є колонка умов")
def wait_conditions_column(portal: BlockingPortal, scratch_url: str) -> None:
    assert _rows(
        portal,
        scratch_url,
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'waitlist' AND column_name = 'conditions'",
    ) == [(1,)]


@given(parsers.parse('в старій схемі є подія борди "{text}"'))
def old_board_event(portal: BlockingPortal, scratch_url: str, text: str) -> None:
    _execute(
        portal,
        scratch_url,
        "INSERT INTO board_events (id, created_at, title, text, notice) "
        "VALUES ('00000000-0000-0000-0000-0000000000e1', now(), '📺 Dune', :text, "
        "'episodes')",
        text=text,
    )


@then(
    parsers.parse(
        'у board_events є колонка details, а подія "{text}" на місці без даних'
    )
)
def board_event_kept(portal: BlockingPortal, scratch_url: str, text: str) -> None:
    columns = _rows(
        portal,
        scratch_url,
        "SELECT count(*) FROM information_schema.columns "
        "WHERE table_name = 'board_events' AND column_name = 'details'",
    )
    assert columns == [(1,)]
    assert _rows(
        portal, scratch_url, "SELECT text, details IS NULL FROM board_events"
    ) == [(text, True)]


def _names(listing: str) -> list[str]:
    return [part.strip().strip('"') for part in listing.split(",")]


@given(parsers.re(r'в старій схемі є твір "(?P<title>[^"]*)" з жанрами (?P<names>.*)'))
def old_work_with_genres(
    portal: BlockingPortal, scratch_url: str, title: str, names: str
) -> None:
    _execute(
        portal,
        scratch_url,
        "INSERT INTO works (id, kind, title, genres) "
        "VALUES (gen_random_uuid(), 'movie', :title, CAST(:genres AS json))",
        title=title,
        genres=json.dumps(_names(names)),
    )


@given(parsers.parse('в старій схемі є твір "{title}" без жанрів'))
def old_work_without_genres(
    portal: BlockingPortal, scratch_url: str, title: str
) -> None:
    _execute(
        portal,
        scratch_url,
        "INSERT INTO works (id, kind, title) VALUES (gen_random_uuid(), 'movie', :title)",
        title=title,
    )


def _has_genre_tables(portal: BlockingPortal, url: str) -> list[bool]:
    rows = _rows(
        portal,
        url,
        "SELECT to_regclass('genres') IS NOT NULL, to_regclass('work_genres') IS NOT NULL",
    )
    return list(rows[0])


@then(parsers.re(r"в довіднику жанрів (?P<names>.*)"))
def genres_in_catalog(portal: BlockingPortal, scratch_url: str, names: str) -> None:
    assert _has_genre_tables(portal, scratch_url) == [True, True], "таблиць жанрів нема"
    rows = _rows(portal, scratch_url, "SELECT name FROM genres ORDER BY name")
    assert [name for (name,) in rows] == sorted(_names(names))


def _linked(portal: BlockingPortal, url: str, title: str) -> list[str]:
    assert _has_genre_tables(portal, url) == [True, True], "таблиць жанрів нема"
    rows = _rows(
        portal,
        url,
        "SELECT g.name FROM work_genres l JOIN genres g ON g.id = l.genre_id "
        "JOIN works w ON w.id = l.work_id WHERE w.title = :title ORDER BY g.name",
        title=title,
    )
    return [name for (name,) in rows]


@then(parsers.re(r'твір "(?P<title>[^"]*)" повʼязаний у довіднику з (?P<names>.*)'))
def work_linked(
    portal: BlockingPortal, scratch_url: str, title: str, names: str
) -> None:
    assert _linked(portal, scratch_url, title) == sorted(_names(names))


@then(parsers.parse('твір "{title}" ні з чим не повʼязаний у довіднику'))
def work_not_linked(portal: BlockingPortal, scratch_url: str, title: str) -> None:
    assert _linked(portal, scratch_url, title) == []


@then(parsers.re(r'в works.genres твору "(?P<title>[^"]*)" лишилося (?P<names>.*)'))
def old_column_kept(
    portal: BlockingPortal, scratch_url: str, title: str, names: str
) -> None:
    rows = _rows(
        portal,
        scratch_url,
        "SELECT genres::text FROM works WHERE title = :title",
        title=title,
    )
    assert [json.loads(raw) for (raw,) in rows] == [_names(names)]


@then("таблиць genres і work_genres нема")
def genre_tables_gone(portal: BlockingPortal, scratch_url: str) -> None:
    assert _has_genre_tables(portal, scratch_url) == [False, False]


@then("таблиці genres і work_genres є")
def genre_tables_exist(portal: BlockingPortal, scratch_url: str) -> None:
    assert _has_genre_tables(portal, scratch_url) == [True, True]
