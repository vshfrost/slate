"""Замір файлу `.torrent`: підключитися → міряти швидкість → прочитати відео → порада. Плюс прибирання."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.job_queue import JsonValue
from application.ports.probe import FileProbe
from application.ports.torrent_files import (
    TorrentFileUnitOfWork,
)
from application.ports.torrents import (
    TorrentStreamer,
)
from application.temporary_torrents import TemporaryTorrents
from application.torrent_file.start import StartTorrentFile
from domain.viewing.advisor import AdvisorConfig


@dataclass(frozen=True, kw_only=True)
class MeasureTorrentFile:
    """Задача: тимчасовий торент у TorrServer живе лише поки міряємо й читаємо."""

    uow: Callable[[], TorrentFileUnitOfWork]
    streamer: TorrentStreamer
    probe: FileProbe
    clock: Clock
    advisor: AdvisorConfig
    space_bytes: int
    starter: StartTorrentFile
    temporary: TemporaryTorrents
    # Збій, якого не чекали: сюди йде лише тип помилки (у тексті може бути вміст файлу).

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class CleanTorrentFile:
    """Задача через 15 хв: файл без вибору зникає разом із тимчасовим торентом."""

    uow: Callable[[], TorrentFileUnitOfWork]
    streamer: TorrentStreamer
    temporary: TemporaryTorrents

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        raise NotImplementedError
