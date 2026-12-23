"""Вибір «Стрімити» чи «Скачати» для файлу `.torrent`: рядок пошуку з одного файлу й задача додавання.

Додає ті самі задачі, що й номер із пошуку: звірка файлів, місце, журнал і твір працюють без змін.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue
from application.ports.messenger import (
    Messenger,
)
from application.ports.searches import SearchUnitOfWork
from application.ports.torrent_files import (
    Choice,
    TorrentFileUnitOfWork,
)
from domain.releases.chain_profile import ChainConfig


class StartUnitOfWork(TorrentFileUnitOfWork, SearchUnitOfWork, Protocol):
    """Файл і рядок пошуку в одній транзакції."""


@dataclass(frozen=True, kw_only=True)
class StartTorrentFile:
    uow: Callable[[], StartUnitOfWork]
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    ids: IdGenerator
    chain: ChainConfig

    async def execute(self, record_id: UUID, choice: Choice) -> None:
        raise NotImplementedError

    async def decide_if_asked(self, record_id: UUID) -> None:
        raise NotImplementedError
