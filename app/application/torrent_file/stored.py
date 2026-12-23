"""Вміст `.torrent`, який slate зберіг для додавання."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.job_queue import JsonValue
from application.ports.torrent_files import TorrentFileUnitOfWork


@dataclass(frozen=True, kw_only=True)
class StoredTorrentFiles:
    uow: Callable[[], TorrentFileUnitOfWork]

    async def content(self, link: str) -> bytes | None:
        raise NotImplementedError

    async def forget(self, payload: Mapping[str, JsonValue]) -> None:
        raise NotImplementedError
