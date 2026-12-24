"""Нотатки тайтлів у BDD: читання й запис через use case, як це роблять борда й чат."""

from anyio.from_thread import BlockingPortal
from sqlalchemy.ext.asyncio import AsyncEngine

from application.board.note import PlayedNotes, TitleNotes
from application.board.wall import BuildWall, Gathered, title_id
from application.ports.notes import TitleNote
from domain.viewing.authorship import plain_name
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from tests.support.clock import FakeClock
from tests.support.torrents import FakeDownloads, FakeStreamer


def title_notes(uow: UnitOfWorkFactory) -> TitleNotes:
    """Use case нотаток із фейковими торрент-сервісами: стіна бачить лише базу."""
    wall = BuildWall(
        uow=uow, streamer=FakeStreamer(FakeClock()), downloads=FakeDownloads()
    )
    return TitleNotes(uow=uow, wall=wall)


def played_notes() -> PlayedNotes:
    return PlayedNotes()


def notes_of(engine: AsyncEngine) -> TitleNotes:
    return title_notes(unit_of_work_factory(engine))


async def id_of(notes: TitleNotes, title: str) -> str:
    """Id тайтла на стіні за його назвою."""
    gathered: Gathered = await notes.wall.gather()
    found = [e for e in gathered.entries if plain_name(e.title) == plain_name(title)]
    assert len(found) == 1, (
        f"тайтл «{title}» на стіні: {len(found)} з {[e.title for e in gathered.entries]}"
    )
    return title_id(found[0])


async def note_text(notes: TitleNotes, title: str) -> str:
    return (await notes.read(await id_of(notes, title))).text


async def note_of(notes: TitleNotes, title: str) -> TitleNote:
    return await notes.read(await id_of(notes, title))


def read_text(portal: BlockingPortal, engine: AsyncEngine, title: str) -> str:
    return portal.call(note_text, notes_of(engine), title)
