"""Що вже є в TorrServer і qBittorrent. Недоступний сервіс дає порожню частину."""

from collections.abc import Mapping
from dataclasses import dataclass

from application.ports.torrents import (
    Downloads,
    TorrentStreamer,
    TorrentsUnavailable,
)
from domain.releases.ownership import CHECK_TITLE, owned_label


@dataclass(frozen=True, slots=True)
class Owned:
    streaming: frozenset[str]
    downloads: Mapping[str, float]

    def label(self, info_hash: str) -> str:
        return owned_label(info_hash, self.streaming, self.downloads)


class OwnedLookup:
    def __init__(self, *, streamer: TorrentStreamer, downloads: Downloads) -> None:
        self._streamer = streamer
        self._downloads = downloads

    async def snapshot(self, listed: Mapping[str, str] | None = None) -> Owned:
        """`listed` — уже прочитаний список TorrServer, щоб не питати вдруге."""
        if listed is None:
            try:
                listed = await self._streamer.listed()
            except TorrentsUnavailable:
                listed = {}
        try:
            downloads = await self._downloads.progress()
        except TorrentsUnavailable:
            downloads = {}
        streaming = frozenset(h for h, title in listed.items() if title != CHECK_TITLE)
        return Owned(streaming, downloads)
