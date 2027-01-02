"""Повна схема адаптера: `Base.metadata` з усіма таблицями (для Alembic і тесту збігу зі схемою).

Нова таблиця контексту — імпорт її класу сюди.
"""

from infrastructure.db.base import Base
from infrastructure.db.board import tables as _board_tables  # noqa: F401
from infrastructure.db.chat_messages import tables as _chat_tables  # noqa: F401
from infrastructure.db.dots import tables as _dots_tables  # noqa: F401
from infrastructure.db.identity import tables as _identity_tables  # noqa: F401
from infrastructure.db.jobs.tables import JobRow
from infrastructure.db.notes import tables as _notes_tables  # noqa: F401
from infrastructure.db.played import tables as _played_tables  # noqa: F401
from infrastructure.db.questions import tables as _question_tables  # noqa: F401
from infrastructure.db.read_files import tables as _read_file_tables  # noqa: F401
from infrastructure.db.remux import tables as _remux_tables  # noqa: F401
from infrastructure.db.runtimes import tables as _runtime_tables  # noqa: F401
from infrastructure.db.search import tables as _search_tables  # noqa: F401
from infrastructure.db.series import tables as _series_tables  # noqa: F401
from infrastructure.db.settings import tables as _settings_tables  # noqa: F401
from infrastructure.db.telegram_updates import tables as _update_tables  # noqa: F401
from infrastructure.db.torrent_files import tables as _torrent_file_tables  # noqa: F401
from infrastructure.db.viewers import tables as _viewers_tables  # noqa: F401
from infrastructure.db.viewing import tables as _viewing_tables  # noqa: F401
from infrastructure.db.waitlist import tables as _waitlist_tables  # noqa: F401
from infrastructure.db.works import tables as _works_tables  # noqa: F401

metadata = Base.metadata

__all__ = ["JobRow", "metadata"]
