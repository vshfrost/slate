"""Що вже є в TorrServer і qBittorrent."""

from application.ports.torrents import Downloads, TorrentStreamer


class OwnedLookup:
    def __init__(self, *, streamer: TorrentStreamer, downloads: Downloads) -> None:
        self._streamer = streamer
        self._downloads = downloads
