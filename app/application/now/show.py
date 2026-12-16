"""`/now`: що зараз на стрімі (TorrServer) й качається (qBittorrent)."""

from dataclasses import dataclass

from application.now import replies
from application.ports.messenger import Messenger
from application.ports.torrents import (
    Downloads,
    DownloadTorrent,
    TorrentStreamer,
    TorrentsUnavailable,
)
from domain.releases.ownership import CHECK_TITLE, DOWNLOAD_CATEGORY


@dataclass(frozen=True, kw_only=True)
class NowList:
    streamer: TorrentStreamer
    downloads: Downloads
    messenger: Messenger

    async def show(self) -> None:
        """Недоступне джерело не ховає друге: замість його рядків — попередження."""
        streams: list[tuple[str, str]] = []
        downloads: list[DownloadTorrent] = []
        warnings: list[str] = []
        try:
            listed = await self.streamer.listed()
        except TorrentsUnavailable:
            warnings.append(replies.NO_STREAMS)
        else:
            streams = sorted(
                (
                    (info_hash, title or info_hash)
                    for info_hash, title in listed.items()
                    if title != CHECK_TITLE  # тимчасовий торент перевірки
                ),
                key=lambda s: (s[1], s[0]),
            )
        try:
            torrents = await self.downloads.torrents()
        except TorrentsUnavailable:
            warnings.append(replies.NO_DOWNLOADS)
        else:
            downloads = sorted(
                (t for t in torrents if t.category == DOWNLOAD_CATEGORY),
                key=lambda t: (t.progress >= 1, t.name, t.info_hash),
            )
        await self.messenger.send(replies.listing(streams, downloads, warnings))
