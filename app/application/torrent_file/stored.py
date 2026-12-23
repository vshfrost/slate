"""Вміст `.torrent`, який slate зберіг для додавання: читання за лінком і прибирання після успіху."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from uuid import UUID

from application.ports.job_queue import JsonValue
from application.ports.torrent_files import STORED_LINK, TorrentFileUnitOfWork


def stored_id(link: str) -> UUID | None:
    """Id файлу з лінка `slate-file:<id>`; `None` — лінк не такий."""
    if not link.startswith(STORED_LINK):
        return None
    try:
        return UUID(hex=link[len(STORED_LINK) :])
    except ValueError:
        return None


@dataclass(frozen=True, kw_only=True)
class StoredTorrentFiles:
    uow: Callable[[], TorrentFileUnitOfWork]

    async def content(self, link: str) -> bytes | None:
        """`None` — файл уже прибрано."""
        record_id = stored_id(link)
        if record_id is None:
            return None
        async with self.uow() as tx:
            record = await tx.torrent_files.get(record_id)
        return None if record is None else record.content

    async def forget(self, payload: Mapping[str, JsonValue]) -> None:
        """Додавання вдалося: файл більше не потрібен. Задачі не з файлу `.torrent` не чіпає."""
        if "torrent_file" not in payload:
            return
        async with self.uow() as tx:
            record = await tx.torrent_files.get(
                UUID(hex=str(payload["torrent_file"])), for_update=True
            )
            if record is not None and record.content is not None:
                await tx.torrent_files.save(replace(record, content=None))
                await tx.commit()
