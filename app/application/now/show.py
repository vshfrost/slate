"""`/now`: що зараз на стрімі й качається."""

from dataclasses import dataclass

from application.ports.messenger import Messenger
from application.ports.torrents import Downloads, TorrentStreamer


@dataclass(frozen=True, kw_only=True)
class NowList:
    streamer: TorrentStreamer
    downloads: Downloads
    messenger: Messenger

    async def show(self) -> None:
        """Заглушка."""
