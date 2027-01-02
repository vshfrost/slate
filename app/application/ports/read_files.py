"""Порт памʼяті прочитаних доріжок: що ffprobe сказав про файл роздачі, за hash роздачі."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from application.ports.unit_of_work import UnitOfWork
from domain.releases.file_facts import FileFacts


@dataclass(frozen=True, slots=True)
class ReadFile:
    facts: FileFacts
    slowness: tuple[str, ...] = ()  # чому файл гальмуватиме стрім; порожньо — нічим


class ReadFilesRepository(Protocol):
    async def get(self, info_hash: str) -> ReadFile | None: ...

    async def remember(self, info_hash: str, file: ReadFile, at: datetime) -> None:
        """Записує прочитане; коли запис уже є — лишає його."""
        ...


class ReadFilesUnitOfWork(UnitOfWork, Protocol):
    @property
    def read_files(self) -> ReadFilesRepository: ...
