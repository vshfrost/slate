"""qBittorrent: куди скачується роздача — підтека теки скачувань."""

import asyncio
from urllib.parse import parse_qs

from application.ports.torrents import TorrentSource
from infrastructure.torrents.qbittorrent import QBittorrentDownloads


def _add(save_path: str, folder: str) -> dict[str, list[str]]:
    bodies: list[bytes] = []
    qbit = QBittorrentDownloads(
        base_url="http://qbit.test",
        user="u",
        password="p",  # noqa: S106
        save_path=save_path,
    )
    qbit._login = lambda: "cookie"  # type: ignore[method-assign]

    def call(
        path: str, cookie: str, data: bytes | None = None, *a: object, **k: object
    ) -> bytes:
        if path.endswith("/torrents/add") and data is not None:
            bodies.append(data)
        return b"Ok."

    qbit._call = call  # type: ignore[method-assign]
    source = TorrentSource(info_hash="a" * 40, link="magnet:?xt=urn:btih:" + "a" * 40)
    asyncio.run(qbit.add(source, "Фільм", "slate", folder))
    return parse_qs(bodies[0].decode())


def test_movie_goes_to_movies_subfolder() -> None:
    assert _add("/downloads/", "movies")["savepath"] == ["/downloads/movies"]


def test_no_folder_keeps_default_save_path() -> None:
    assert "savepath" not in _add("/downloads", "")
