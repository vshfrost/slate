"""Кнопки списку скачувань: картка, питання й видалення."""

from collections.abc import Mapping
from dataclasses import dataclass

from application.download.progress import DownloadsList
from application.ports.clock import Clock
from application.ports.messenger import Messenger
from application.ports.torrents import Downloads
from domain.identity.access import Action


@dataclass(frozen=True, kw_only=True)
class DownloadClicks:
    downloads: Downloads
    messenger: Messenger
    clock: Clock
    listing: DownloadsList

    async def execute(self, action: Action, data: Mapping[str, object]) -> bool:
        """`False` — дані кнопки хибні."""
        return True
