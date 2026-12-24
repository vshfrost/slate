"""Скільки місця лишилося для нових скачувань: одне правило для видачі й для самого скачування."""

from collections.abc import Callable
from dataclasses import dataclass

from application.ports.torrents import Downloads, DownloadTorrent, TorrentsUnavailable
from application.ports.viewing import ViewingUnitOfWork
from application.settings.profile import CurrentProfile
from domain.releases.ownership import DOWNLOAD_CATEGORY


@dataclass(frozen=True, slots=True)
class Space:
    limit: int  # ліміт скачувань із бази
    used: int  # скільки вже займають скачування slate
    free: int | None  # вільне місце на диску; `None` — qBittorrent не сказав
    pending: int  # що ще докачується

    @property
    def by_limit(self) -> int:
        return self.limit - self.used

    @property
    def by_disk(self) -> int | None:
        return None if self.free is None else self.free - self.pending

    @property
    def left(self) -> int:
        """Менше з двох: за лімітом і за диском; не менше нуля."""
        room = self.by_limit
        if (disk := self.by_disk) is not None:
            room = min(room, disk)
        return max(room, 0)


@dataclass(frozen=True, kw_only=True)
class SpaceLeft:
    viewing: Callable[[], ViewingUnitOfWork]
    downloads: Downloads
    profile: CurrentProfile

    async def measure(self, torrents: list[DownloadTorrent] | None = None) -> Space:
        """Місце зараз; `TorrentsUnavailable` — qBittorrent не відповів.

        `torrents` — уже прочитаний список, щоб не питати qBittorrent удруге.
        """
        if torrents is None:
            torrents = await self.downloads.torrents()
        ours = [t for t in torrents if t.category == DOWNLOAD_CATEGORY]
        async with self.viewing() as tx:
            # Magnet без метаданих qBittorrent рахує за 0: беремо розмір з історії.
            stored = sum(
                (
                    await tx.viewing.downloaded_sizes(
                        [t.info_hash for t in ours if t.size <= 0]
                    )
                ).values()
            )
        return Space(
            limit=(await self.profile.current()).limit_bytes,
            used=sum(t.size for t in ours) + stored,
            free=await self.downloads.free_space(),
            pending=sum(t.amount_left for t in torrents) + stored,
        )

    async def for_search(self) -> tuple[int, bool]:
        """(скільки лишилося, чи це справжній залишок).

        qBittorrent мовчить — повний ліміт, як до появи залишку, і `False`.
        """
        try:
            return (await self.measure()).left, True
        except TorrentsUnavailable:
            return (await self.profile.current()).limit_bytes, False
