"""Unit of work на AsyncSession: одна транзакція на операцію use case.

Без `commit()` усе відкочується при виході — і при помилці, і при звичайному завершенні.
Репозиторії контекстів отримують `session` цього UoW.
"""

from collections.abc import Callable
from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from infrastructure.db.board.repository import SqlAlchemyBoardRepository
from infrastructure.db.chat_messages.repository import SqlAlchemyChatMessageRepository
from infrastructure.db.dots.repository import SqlAlchemyDotRepository
from infrastructure.db.identity.repository import SqlAlchemyUserRepository
from infrastructure.db.notes.repository import SqlAlchemyNotesRepository
from infrastructure.db.played.repository import SqlAlchemyPlayedRepository
from infrastructure.db.questions.repository import SqlAlchemyQuestionRepository
from infrastructure.db.read_files.repository import SqlAlchemyReadFilesRepository
from infrastructure.db.remux.repository import SqlAlchemyRemuxRepository
from infrastructure.db.search.repository import SqlAlchemySearchRepository
from infrastructure.db.series.repository import SqlAlchemySeriesRepository
from infrastructure.db.settings.repository import SqlAlchemySettingsRepository
from infrastructure.db.telegram_updates.repository import (
    SqlAlchemyUpdateOffsetRepository,
)
from infrastructure.db.torrent_files.repository import (
    SqlAlchemyTorrentFileRepository,
)
from infrastructure.db.viewers.repository import SqlAlchemyViewersRepository
from infrastructure.db.viewing.repository import SqlAlchemyViewingRepository
from infrastructure.db.waitlist.repository import SqlAlchemyWaitlistRepository
from infrastructure.db.wall.repository import SqlAlchemyWallRepository
from infrastructure.db.works.repository import SqlAlchemyWorksRepository


class SqlAlchemyUnitOfWork:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions
        self._session: AsyncSession | None = None

    @property
    def session(self) -> AsyncSession:
        if self._session is None:
            raise RuntimeError("UnitOfWork використовується поза `async with`")
        return self._session

    @property
    def users(self) -> SqlAlchemyUserRepository:
        return SqlAlchemyUserRepository(self.session)

    @property
    def chat_messages(self) -> SqlAlchemyChatMessageRepository:
        return SqlAlchemyChatMessageRepository(self.session)

    @property
    def update_offsets(self) -> SqlAlchemyUpdateOffsetRepository:
        return SqlAlchemyUpdateOffsetRepository(self.session)

    @property
    def questions(self) -> SqlAlchemyQuestionRepository:
        return SqlAlchemyQuestionRepository(self.session)

    @property
    def searches(self) -> SqlAlchemySearchRepository:
        return SqlAlchemySearchRepository(self.session)

    @property
    def viewers(self) -> SqlAlchemyViewersRepository:
        return SqlAlchemyViewersRepository(self.session)

    @property
    def viewing(self) -> SqlAlchemyViewingRepository:
        return SqlAlchemyViewingRepository(self.session)

    @property
    def remuxes(self) -> SqlAlchemyRemuxRepository:
        return SqlAlchemyRemuxRepository(self.session)

    @property
    def waitlist(self) -> SqlAlchemyWaitlistRepository:
        return SqlAlchemyWaitlistRepository(self.session)

    @property
    def series(self) -> SqlAlchemySeriesRepository:
        return SqlAlchemySeriesRepository(self.session)

    @property
    def board(self) -> SqlAlchemyBoardRepository:
        return SqlAlchemyBoardRepository(self.session)

    @property
    def notes(self) -> SqlAlchemyNotesRepository:
        return SqlAlchemyNotesRepository(self.session)

    @property
    def played(self) -> SqlAlchemyPlayedRepository:
        return SqlAlchemyPlayedRepository(self.session)

    @property
    def torrent_files(self) -> SqlAlchemyTorrentFileRepository:
        return SqlAlchemyTorrentFileRepository(self.session)

    @property
    def read_files(self) -> SqlAlchemyReadFilesRepository:
        return SqlAlchemyReadFilesRepository(self.session)

    @property
    def settings(self) -> SqlAlchemySettingsRepository:
        return SqlAlchemySettingsRepository(self.session)

    @property
    def dots(self) -> SqlAlchemyDotRepository:
        return SqlAlchemyDotRepository(self.session)

    @property
    def wall(self) -> SqlAlchemyWallRepository:
        return SqlAlchemyWallRepository(self.session)

    @property
    def works(self) -> SqlAlchemyWorksRepository:
        return SqlAlchemyWorksRepository(self.session)

    async def __aenter__(self) -> Self:
        self._session = self._sessions()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        session, self._session = self.session, None
        try:
            await session.rollback()
        finally:
            await session.close()

    async def commit(self) -> None:
        await self.session.commit()


type UnitOfWorkFactory = Callable[[], SqlAlchemyUnitOfWork]


def unit_of_work_factory(engine: AsyncEngine) -> UnitOfWorkFactory:
    """Новий UoW на кожну операцію; спільні лише engine і фабрика сесій."""
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    return lambda: SqlAlchemyUnitOfWork(sessions)
