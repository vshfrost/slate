"""Кроки для features/work_genres.feature і features/work_genres_backfill.feature."""

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Literal
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.ports.media import CardDetails, CatalogUnavailable
from application.works.genres import BackfillGenres
from domain.works.work import Work
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from tests.support.clock import FakeClock
from tests.support.concurrency import TaskGroupConcurrently
from tests.support.work_genres import (
    catalog_names,
    linked_names,
    works_with_genres,
)

scenarios("features/work_genres.feature", "features/work_genres_backfill.feature")


@dataclass
class World:
    ids: dict[str, UUID] = field(default_factory=dict)
    failures: list[object] = field(default_factory=list)
    failure: Exception | None = None
    counter: int = 0

    def next_id(self) -> UUID:
        self.counter += 1
        return UUID(int=0xE000 + self.counter)


class GenreCatalog:
    """Каталог: що він знає про жанри за id TMDB; `Exception` — збій, `None` у значенні — не знає тайтл."""

    def __init__(self) -> None:
        self.known: dict[int, CardDetails | Exception | None] = {}
        self.asked: list[int] = []

    async def card_details(
        self, tmdb_id: int, kind: Literal["movie", "tv"]
    ) -> CardDetails | None:
        self.asked.append(tmdb_id)
        answer = self.known.get(tmdb_id)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def catalog() -> GenreCatalog:
    return GenreCatalog()


def _names(listing: str) -> list[str]:
    return [part.strip().strip('"') for part in listing.split(",")]


def _add_work(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    tmdb_id: int | None,
) -> None:
    work_id = world.next_id()

    async def add() -> None:
        async with uow() as tx:
            await tx.works.add(
                Work(id=work_id, kind="movie", title=title, year=2021, tmdb_id=tmdb_id)
            )
            await tx.commit()

    portal.call(add)
    world.ids[title] = work_id


@given(parsers.parse('твори "{first}" і "{second}"'))
def two_works(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    first: str,
    second: str,
) -> None:
    _add_work(portal, uow, world, first, None)
    _add_work(portal, uow, world, second, None)


async def _save(
    uow: UnitOfWorkFactory, clock: FakeClock, work_id: UUID, genres: list[str] | None
) -> None:
    async with uow() as tx:
        await tx.works.set_card_details(
            work_id, CardDetails(genres=genres), clock.now()
        )
        await tx.commit()


@when(parsers.parse('для "{title}" збережено жанри з джерела: {names}'))
def save_genres(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    world: World,
    title: str,
    names: str,
) -> None:
    portal.call(_save, uow, clock, world.ids[title], _names(names))


@when(parsers.parse('для "{title}" джерело жанрів не назвало'))
def save_no_genres(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    world: World,
    title: str,
) -> None:
    portal.call(_save, uow, clock, world.ids[title], None)


@when(
    parsers.parse(
        'одночасно для "{first}" і "{second}" збережено жанри з джерела: {names}'
    )
)
def save_concurrently(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    world: World,
    first: str,
    second: str,
    names: str,
) -> None:
    async def both() -> tuple[object, object]:
        return await TaskGroupConcurrently().settle(
            _save(uow, clock, world.ids[first], _names(names)),
            _save(uow, clock, world.ids[second], _names(names)),
        )

    world.failures = [r for r in portal.call(both) if isinstance(r, Exception)]


@then("жодне збереження не впало")
def nothing_failed(world: World) -> None:
    assert world.failures == []


@then(parsers.parse("в довіднику жанрів: {names}"))
def catalog_is(portal: BlockingPortal, engine: AsyncEngine, names: str) -> None:
    assert portal.call(catalog_names, engine) == sorted(_names(names))


@then(parsers.parse('твір "{title}" повʼязаний з жанрами: {names}'))
def work_is_linked(
    portal: BlockingPortal, engine: AsyncEngine, title: str, names: str
) -> None:
    assert portal.call(linked_names, engine, title) == sorted(_names(names))


# --- дозаповнення ---


@given(parsers.re(r"(?P<n>\d+) (?:творів|твори|твір) без жанрів з id TMDB від 101"))
def works_without_genres(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, n: str
) -> None:
    for tmdb_id in range(101, 101 + int(n)):
        _add_work(portal, uow, world, f"Твір {tmdb_id}", tmdb_id)


@given(parsers.parse('твір "{title}" без id TMDB'))
def work_without_tmdb(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str
) -> None:
    _add_work(portal, uow, world, title, None)


@given(parsers.parse("каталог знає жанри кожного твору: {names}"))
def catalog_knows_all(world: World, catalog: GenreCatalog, names: str) -> None:
    for title in world.ids:
        tmdb_id = int(title.removeprefix("Твір "))
        catalog.known[tmdb_id] = CardDetails(genres=_names(names))


@given("каталог не називає жанрів жодного твору")
def catalog_knows_no_genres(world: World, catalog: GenreCatalog) -> None:
    for title in world.ids:
        catalog.known[int(title.removeprefix("Твір "))] = CardDetails()


@given(parsers.parse("каталог не відповідає про твір з id TMDB {tmdb:d}"))
def catalog_down_for(catalog: GenreCatalog, tmdb: int) -> None:
    catalog.known[tmdb] = CatalogUnavailable("Каталог не відповідає")


@given(parsers.parse("твір з id TMDB {tmdb:d} уже має жанри: {names}"))
def work_has_genres(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    world: World,
    tmdb: int,
    names: str,
) -> None:
    portal.call(_save, uow, clock, world.ids[f"Твір {tmdb}"], _names(names))


@given("минуло дві доби")
@when("минуло дві доби")
def two_days(clock: FakeClock) -> None:
    clock.advance(timedelta(days=2))


@when("фонова задача дозаповнення жанрів виконується")
def run_backfill(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    catalog: GenreCatalog,
    clock: FakeClock,
    world: World,
) -> None:
    job = BackfillGenres(uow=uow, catalog=catalog, clock=clock)

    async def run() -> None:
        try:
            await job.execute({})
        except Exception as error:
            world.failure = error

    portal.call(run)


@then("задача закінчилась без помилки")
def job_ok(world: World) -> None:
    assert world.failure is None, repr(world.failure)


@then(parsers.parse("жанри мають {have:d} творів із {total:d}"))
def works_have_genres(
    portal: BlockingPortal, engine: AsyncEngine, world: World, have: int, total: int
) -> None:
    assert len(world.ids) == total
    assert portal.call(works_with_genres, engine) == have


@then(parsers.parse("твір з id TMDB {tmdb:d} без жанрів"))
def work_has_none(portal: BlockingPortal, engine: AsyncEngine, tmdb: int) -> None:
    assert portal.call(linked_names, engine, f"Твір {tmdb}") == []


@then(parsers.parse("твір з id TMDB {tmdb:d} має жанри: {names}"))
def work_has(
    portal: BlockingPortal, engine: AsyncEngine, tmdb: int, names: str
) -> None:
    assert portal.call(linked_names, engine, f"Твір {tmdb}") == sorted(_names(names))


@then(parsers.parse("каталог питали лише про твір з id TMDB {tmdb:d}"))
def asked_only(catalog: GenreCatalog, tmdb: int) -> None:
    assert catalog.asked == [tmdb]


@then("каталог не питали")
def not_asked(catalog: GenreCatalog) -> None:
    assert catalog.asked == []


@then(parsers.parse("каталог питали про твір з id TMDB {tmdb:d} один раз"))
def asked_once(catalog: GenreCatalog, tmdb: int) -> None:
    assert catalog.asked.count(tmdb) == 1


@then(parsers.parse("каталог питали про твір з id TMDB {tmdb:d} двічі"))
def asked_twice(catalog: GenreCatalog, tmdb: int) -> None:
    assert catalog.asked.count(tmdb) == 2
