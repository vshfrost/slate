"""Кроки для features/title_notes.feature: нотатка тайтла через use case `TitleNotes`."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when

from application.board.note import TitleNotes
from application.ports.job_queue import JobQueue
from application.ports.played import Played
from application.ports.viewing import View
from application.works.link import LinkWork
from domain.identity.ids import UserId
from domain.shared.errors import NotFound
from domain.works.errors import NoteChanged
from domain.works.work import Work, WorkFacts
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from tests.support.ids import SequentialIds
from tests.support.title_notes import id_of, title_notes
from tests.support.torrents import info_hash_of

scenarios("features/title_notes.feature")

_USER = UserId(UUID(int=1))
_START = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)


@dataclass
class World:
    counter: int = 0
    works: dict[str, UUID] = field(default_factory=dict)
    refusal: Exception | None = None
    unnamed: list[UUID] = field(default_factory=list)

    def next_id(self) -> UUID:
        self.counter += 1
        return UUID(int=0xC000 + self.counter)

    def moment(self) -> datetime:
        return _START + timedelta(minutes=self.counter)


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def uow(engine: object) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)  # type: ignore[arg-type]


@pytest.fixture
def notes(uow: UnitOfWorkFactory) -> TitleNotes:
    return title_notes(uow)


def _work(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    year: int,
    *,
    tmdb_id: int | None = None,
) -> UUID:
    work_id = world.next_id()

    async def add() -> None:
        async with uow() as tx:
            await tx.works.add(
                Work(id=work_id, kind="movie", title=title, year=year, tmdb_id=tmdb_id)
            )
            await tx.commit()

    portal.call(add)
    return work_id


def _addition(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    work_id: UUID,
) -> None:
    view_id = world.next_id()

    async def add() -> None:
        async with uow() as tx:
            await tx.viewing.add_view(
                View(
                    id=view_id,
                    user_id=_USER,
                    title=title,
                    quality="1080p",
                    tracker="Toloka",
                    info_hash=info_hash_of(f"{title}-{view_id.int}"),
                    watched_at=world.moment(),
                    work_id=work_id,
                )
            )
            await tx.commit()

    portal.call(add)


def _played(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str, year: int
) -> None:
    played_id = world.next_id()

    async def add() -> None:
        async with uow() as tx:
            await tx.played.add(
                Played(
                    id=played_id,
                    key=f"movie|{title}|{played_id.int}",
                    kind="movie",
                    title=title,
                    year=year,
                    season=None,
                    last_episode=None,
                    played_at=world.moment(),
                )
            )
            await tx.commit()

    portal.call(add)


@given(parsers.parse('твір "{title}" {year:d}'))
def work_with_addition(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str, year: int
) -> None:
    work_id = _work(portal, uow, world, title, year)
    world.works[title] = work_id
    _addition(portal, uow, world, title, work_id)


@when(parsers.parse('тайтл "{title}" додали ще раз'))
def added_again(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str
) -> None:
    _addition(portal, uow, world, title, world.works[title])


@given(parsers.parse('переглянуте без твору: фільм "{title}" {year:d}'))
def played_without_work(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str, year: int
) -> None:
    _played(portal, uow, world, title, year)


@when(parsers.parse('той самий фільм "{title}" {year:d} додивились ще раз'))
def watched_again(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str, year: int
) -> None:
    _played(portal, uow, world, title, year)


@given(
    parsers.re(
        r'записано нотатку тайтла "(?P<title>[^"]+)" з ревізією (?P<revision>\d+): "(?P<text>[^"]*)"$'
    )
)
@when(
    parsers.re(
        r'записано нотатку тайтла "(?P<title>[^"]+)" з ревізією (?P<revision>\d+): "(?P<text>[^"]*)"$'
    )
)
def writes(
    portal: BlockingPortal,
    notes: TitleNotes,
    title: str,
    revision: str,
    text: str,
) -> None:
    async def save() -> None:
        await notes.save(await id_of(notes, title), text, int(revision))

    portal.call(save)


@given(
    parsers.re(
        r'правка тайтла "(?P<title>[^"]+)" зі старою ревізією (?P<revision>\d+): "(?P<text>[^"]*)"$'
    )
)
@when(
    parsers.re(
        r'правка тайтла "(?P<title>[^"]+)" зі старою ревізією (?P<revision>\d+): "(?P<text>[^"]*)"$'
    )
)
def stale_write(
    portal: BlockingPortal,
    notes: TitleNotes,
    world: World,
    title: str,
    revision: str,
    text: str,
) -> None:
    async def save() -> None:
        try:
            await notes.save(await id_of(notes, title), text, int(revision))
        except NoteChanged as refusal:
            world.refusal = refusal

    portal.call(save)


@then("правку відхилено: нотатку вже змінили")
def refused(world: World) -> None:
    assert isinstance(world.refusal, NoteChanged)


@then(
    parsers.re(
        r'нотатка тайтла "(?P<title>[^"]+)" — "(?P<text>[^"]*)", ревізія (?P<revision>\d+)$'
    )
)
def note_is(
    portal: BlockingPortal, notes: TitleNotes, title: str, text: str, revision: str
) -> None:
    async def read() -> tuple[str, int]:
        found = await notes.read(await id_of(notes, title))
        return found.text, found.revision

    assert portal.call(read) == (text, int(revision))


@then(parsers.parse('читання нотатки тайтла "{wanted}" відхилено: тайтла нема'))
def unknown_title(portal: BlockingPortal, notes: TitleNotes, wanted: str) -> None:
    async def read() -> None:
        with pytest.raises(NotFound):
            await notes.read(wanted)

    portal.call(read)


@when(parsers.parse('додавання "{title}" {year:d} дістало твір з id TMDB {tmdb:d}'))
def late_id(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    queue: JobQueue,
    title: str,
    year: int,
    tmdb: int,
) -> None:
    link = LinkWork(uow=uow, ids=SequentialIds(start=700), queue=queue)
    facts = WorkFacts(kind="movie", title=title, year=year, tmdb_id=tmdb)
    portal.call(link.execute, facts)


@given(parsers.parse('два твори без id з назвою "{title}" {year:d}'))
def two_works(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str, year: int
) -> None:
    for _ in range(2):
        work_id = _work(portal, uow, world, title, year)
        world.unnamed.append(work_id)
        _addition(portal, uow, world, title, work_id)


def _write_to(
    portal: BlockingPortal, notes: TitleNotes, work_id: UUID, text: str
) -> None:
    portal.call(notes.save, str(work_id), text, 0)


@given(parsers.parse('першому з них записано нотатку "{text}"'))
def first_note(
    portal: BlockingPortal, notes: TitleNotes, world: World, text: str
) -> None:
    _write_to(portal, notes, world.unnamed[0], text)


@given(parsers.parse('другому з них записано нотатку "{text}"'))
def second_note(
    portal: BlockingPortal, notes: TitleNotes, world: World, text: str
) -> None:
    _write_to(portal, notes, world.unnamed[1], text)


@then(parsers.parse('нотатка єдиного твору "{title}" містить "{first}" і "{second}"'))
def merged_note(
    portal: BlockingPortal, notes: TitleNotes, title: str, first: str, second: str
) -> None:
    async def read() -> str:
        return (await notes.read(await id_of(notes, title))).text

    text = portal.call(read)
    assert first in text
    assert second in text
