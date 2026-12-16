"""TorrServer."""

from application.ports.torrents import TorrentFile, TorrentSource, TorrentsUnavailable


class TorrServer:
    async def listed(self) -> dict[str, str]:
        raise TorrentsUnavailable("ще не реалізовано")

    async def load(self, link: str, within: float) -> TorrentSource:
        raise TorrentsUnavailable("ще не реалізовано")

    async def add(self, source: TorrentSource, title: str, within: float) -> None:
        raise TorrentsUnavailable("ще не реалізовано")

    async def files(self, info_hash: str, within: float) -> list[TorrentFile]:
        raise TorrentsUnavailable("ще не реалізовано")

    async def remove(self, info_hash: str) -> None:
        raise TorrentsUnavailable("ще не реалізовано")

    def stream_url(self, info_hash: str, file_id: int) -> str:
        return ""


class NoDownloads:
    async def progress(self) -> dict[str, float]:
        raise TorrentsUnavailable("ще не реалізовано")
