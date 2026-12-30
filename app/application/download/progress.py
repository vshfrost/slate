"""Скачування slate для `/now`: власні торенти, «готово з початку», стан авторемуксу."""

from collections.abc import Callable
from datetime import timedelta

from application.ports.remux import RemuxUnitOfWork
from application.ports.torrents import Downloads, DownloadTorrent
from application.remux import replies as remux_replies
from domain.releases.ownership import DOWNLOAD_CATEGORY
from domain.releases.remux import RemuxState

REFRESH_EVERY = timedelta(seconds=10)  # не частіше
_BUSY = (RemuxState.WAITING, RemuxState.ANALYZING, RemuxState.REMUXING)


async def own_downloads(downloads: Downloads) -> list[DownloadTorrent]:
    """Скачування slate: спершу повністю скачані, далі ті, що ще качаються."""
    return sorted(
        (t for t in await downloads.torrents() if t.category == DOWNLOAD_CATEGORY),
        key=lambda t: (t.progress < 1, t.name, t.info_hash),
    )


async def from_start(downloads: Downloads, torrent: DownloadTorrent) -> int | None:
    """«Готово з початку» для рядка; у скачаного його нема."""
    if torrent.progress >= 1:
        return None
    return await downloads.ready_from_start(torrent.info_hash)


async def remux_progress(
    remuxes: Callable[[], RemuxUnitOfWork] | None, torrents: list[DownloadTorrent]
) -> tuple[dict[str, str], bool]:
    """Стан авторемуксу скачаних для рядків і чи хоч один ще триває."""
    if remuxes is None or not torrents:
        return {}, False
    async with remuxes() as tx:
        found = await tx.remuxes.of([t.info_hash for t in torrents])
    finished = {
        t.info_hash: found[t.info_hash]
        for t in torrents
        if t.progress >= 1 and t.info_hash in found
    }
    steps = {
        info_hash: remux_replies.step(remux, downloaded=True)
        for info_hash, remux in finished.items()
    }
    return steps, any(remux.state in _BUSY for remux in finished.values())
