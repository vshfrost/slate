"""Кроки для features/viewers.feature."""

import os
import subprocess
import sys
from datetime import UTC, datetime
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.played.record import PlaybackEvent, RecordPlayback
from infrastructure.db.engine import create_engine
from infrastructure.db.migrate import downgrade, upgrade
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from tests.support.ids import SequentialIds

scenarios("features/viewers.feature")

SHARED = "Спільний"


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def record(uow: UnitOfWorkFactory, ids: SequentialIds) -> RecordPlayback:
    return RecordPlayback(uow=uow, ids=ids)


@pytest.fixture
def outcome() -> dict[str, list[BaseException | None]]:
    """Чим закінчились процеси міграції кроку `Коли`."""
    return {}


def _on(portal: BlockingPortal, url: str, work: Any) -> Any:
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

    rows: list[Any] = _on(portal, url, work)
    return rows


def _exists(portal: BlockingPortal, url: str, table: str, column: str) -> bool:
    found = _rows(
        portal,
        url,
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = :table AND column_name = :column",
        table=table,
        column=column,
    )
    return bool(found)


def _viewer_names(portal: BlockingPortal, url: str) -> list[str]:
    if not _rows(portal, url, "SELECT 1 FROM pg_tables WHERE tablename = 'viewers'"):
        return []
    return [row[0] for row in _rows(portal, url, "SELECT name FROM viewers ORDER BY 1")]


@given("окрема порожня база")
def scratch_database(scratch_url: str) -> None:
    assert scratch_url


@given(parsers.parse("міграції накочено до {revision:d}"))
def migrated_to(portal: BlockingPortal, scratch_url: str, revision: int) -> None:
    _on(portal, scratch_url, lambda s: upgrade(s, f"{revision:04d}"))


@when("міграції накочено до head")
def migrated_up(portal: BlockingPortal, scratch_url: str) -> None:
    _on(portal, scratch_url, upgrade)


@when(parsers.parse("міграції відкочено з head до {revision:d}"))
def migrated_back(portal: BlockingPortal, scratch_url: str, revision: int) -> None:
    _on(portal, scratch_url, lambda s: downgrade(s, f"{revision:04d}"))


@when("два процеси одночасно накочують міграції до head")
def two_processes(
    scratch_url: str, outcome: dict[str, list[BaseException | None]]
) -> None:
    """Справжні процеси `python -m bootstrap.migrate`, як у двох контейнерах: Alembic в одному процесі паралельно не працює."""
    env = {**os.environ, "SLATE_DATABASE_URL": scratch_url}
    started = [
        subprocess.Popen(
            [sys.executable, "-m", "bootstrap.migrate"],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        for _ in range(2)
    ]
    outcome["done"] = []
    for process in started:
        log, _ = process.communicate(timeout=120)
        outcome["done"].append(None if process.returncode == 0 else RuntimeError(log))


@then("обидва процеси закінчились без помилки")
def both_finished(outcome: dict[str, list[BaseException | None]]) -> None:
    assert outcome["done"] == [None, None]


@given(
    parsers.parse(
        "в старій схемі є {plays:d} записи переглянутого з {versions:d} переглядами"
    )
)
def old_history(
    portal: BlockingPortal, scratch_url: str, plays: int, versions: int
) -> None:
    async def work(scratch: AsyncEngine) -> None:
        async with scratch.begin() as conn:
            for number in range(plays):
                await conn.execute(
                    text(
                        "INSERT INTO played (id, key, kind, title, played_at) "
                        "VALUES (CAST(:id AS uuid), :key, 'movie', :key, now())"
                    ),
                    {
                        "id": f"00000000-0000-0000-0000-00000000010{number}",
                        "key": f"f{number}",
                    },
                )
            for number in range(versions):
                await conn.execute(
                    text(
                        "INSERT INTO played_versions (id, played_id, episode, played_at) "
                        "VALUES (CAST(:id AS uuid), CAST(:played AS uuid), 0, "
                        "now() + make_interval(secs => :shift))"
                    ),
                    {
                        "id": f"00000000-0000-0000-0000-00000000020{number}",
                        "played": f"00000000-0000-0000-0000-00000000010{number % plays}",
                        "shift": number,
                    },
                )

    _on(portal, scratch_url, work)


@then(parsers.parse('акаунти: "{names}"'))
def viewers_are(portal: BlockingPortal, scratch_url: str, names: str) -> None:
    assert _viewer_names(portal, scratch_url) == names.split(", ")


@then(parsers.parse("записів переглянутого: {plays:d}, переглядів: {versions:d}"))
def history_sizes(
    portal: BlockingPortal, scratch_url: str, plays: int, versions: int
) -> None:
    found = _rows(
        portal,
        scratch_url,
        "SELECT (SELECT count(*) FROM played), (SELECT count(*) FROM played_versions)",
    )
    assert found == [(plays, versions)]


def _owners(
    portal: BlockingPortal, url: str, title: str = "%"
) -> list[tuple[str, str]]:
    """Пари (таблиця, імʼя акаунта) для кожного запису й перегляду; без колонки — один маркер."""
    if not (
        _exists(portal, url, "played", "viewer_id")
        and _exists(portal, url, "played_versions", "viewer_id")
    ):
        return [("немає колонки viewer_id", "")]
    plays = _rows(
        portal,
        url,
        "SELECT v.name FROM played p LEFT JOIN viewers v ON v.id = p.viewer_id "
        "WHERE p.title LIKE :title",
        title=title,
    )
    versions = _rows(
        portal,
        url,
        "SELECT v.name FROM played_versions pv JOIN played p ON p.id = pv.played_id "
        "LEFT JOIN viewers v ON v.id = pv.viewer_id WHERE p.title LIKE :title",
        title=title,
    )
    return [("played", str(row[0])) for row in plays] + [
        ("played_versions", str(row[0])) for row in versions
    ]


@then(
    parsers.parse(
        'кожен запис переглянутого й кожен перегляд належить акаунту "{name}"'
    )
)
def everything_belongs(portal: BlockingPortal, scratch_url: str, name: str) -> None:
    owners = _owners(portal, scratch_url)
    assert len(owners) == 5
    assert {owner for _, owner in owners} == {name}


def _at(stamp: str) -> datetime:
    return datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)


@when(parsers.parse('фільм "{title}" {year:d} додивились до кінця "{at}"'))
def movie_finished(
    portal: BlockingPortal, record: RecordPlayback, title: str, year: int, at: str
) -> None:
    portal.call(
        record.execute,
        PlaybackEvent(
            notification_type="PlaybackStop",
            item_type="Movie",
            played_to_completion=True,
            name=title,
            year=year,
            at=_at(at),
        ),
    )


@when(
    parsers.parse(
        'серію {episode:d} сезону {season:d} серіалу "{title}" додивились до кінця "{at}"'
    )
)
def episode_finished(
    portal: BlockingPortal,
    record: RecordPlayback,
    episode: int,
    season: int,
    title: str,
    at: str,
) -> None:
    portal.call(
        record.execute,
        PlaybackEvent(
            notification_type="PlaybackStop",
            item_type="Episode",
            played_to_completion=True,
            series_name=title,
            season=season,
            episode=episode,
            at=_at(at),
        ),
    )


@then(
    parsers.parse(
        'запис переглянутого "{title}" і його перегляд належать акаунту "{name}"'
    )
)
def new_belongs(
    portal: BlockingPortal, engine: AsyncEngine, title: str, name: str
) -> None:
    url = engine.url.render_as_string(hide_password=False)
    owners = _owners(portal, url, title)
    assert sorted(owners) == [("played", name), ("played_versions", name)]
