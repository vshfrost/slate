"""Кабінет: що показати про slate. Лише читання; збій сервісу не ламає решту, а потрапляє в `problems`."""

from collections.abc import Callable
from dataclasses import dataclass, field

from application.ports.account import TelegramDirectory, TelegramUnavailable
from application.ports.torrents import Downloads, TorrentsUnavailable
from application.ports.viewing import ViewingUnitOfWork
from application.settings.desk import AppSettings, CurrentSettings
from application.settings.profile import CurrentProfile
from domain.releases.ownership import DOWNLOAD_CATEGORY

TELEGRAM_COMMAND = "slate setup telegram"


@dataclass(frozen=True, slots=True)
class Disk:
    used_bytes: int  # скільки зайняли скачування slate
    limit_bytes: int  # межа скачувань slate
    free_bytes: int | None  # вільно на диску; `None` — невідомо
    available_bytes: (
        int  # скільки ще можна скачати: менше з залишку межі й вільного на диску
    )


@dataclass(frozen=True, slots=True)
class Telegram:
    connected: bool
    group: str | None = None
    bot_name: str | None = None
    bot_username: str | None = None
    command: str | None = None


@dataclass(frozen=True, slots=True)
class Problem:
    service: str
    text: str


@dataclass(frozen=True, slots=True)
class AccountView:
    version: str
    settings: AppSettings
    telegram: Telegram
    disk: Disk | None  # `None` — qBittorrent не відповів
    problems: list[Problem] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class AccountDesk:
    version: str
    profile: CurrentProfile
    settings: CurrentSettings
    downloads: Downloads
    viewing: Callable[[], ViewingUnitOfWork]
    # `None` — свого бота Telegram нема (канал не вибрано чи це notificator).
    telegram: TelegramDirectory | None

    async def view(self) -> AccountView:
        problems: list[Problem] = []
        disk = await self._disk(problems)
        telegram = await self._telegram(problems)
        return AccountView(
            version=self.version,
            settings=await self.settings.current(),
            telegram=telegram,
            disk=disk,
            problems=problems,
        )

    async def _disk(self, problems: list[Problem]) -> Disk | None:
        try:
            torrents = [
                t
                for t in await self.downloads.torrents()
                if t.category == DOWNLOAD_CATEGORY
            ]
            free = await self.downloads.free_space()
        except TorrentsUnavailable:
            problems.append(
                Problem(
                    "qBittorrent", "qBittorrent не відповідає: місце на диску невідоме"
                )
            )
            return None
        async with self.viewing() as tx:
            # Як у скачуванні: magnet без метаданих qBittorrent рахує за 0, тож беремо розмір з історії.
            stored = await tx.viewing.downloaded_sizes(
                [t.info_hash for t in torrents if t.size <= 0]
            )
        used = sum(t.size for t in torrents) + sum(stored.values())
        limit = (await self.profile.current()).limit_bytes
        available = max(limit - used, 0)
        if free is not None:
            available = min(available, free)
        return Disk(
            used_bytes=used,
            limit_bytes=limit,
            free_bytes=free,
            available_bytes=available,
        )

    async def _telegram(self, problems: list[Problem]) -> Telegram:
        if self.telegram is None:
            return Telegram(connected=False, command=TELEGRAM_COMMAND)
        try:
            who = await self.telegram.identity()
        except TelegramUnavailable:
            problems.append(
                Problem("Telegram", "Telegram не відповідає: назв групи й бота нема")
            )
            return Telegram(connected=True)
        return Telegram(
            connected=True,
            group=who.group,
            bot_name=who.bot_name,
            bot_username=who.bot_username,
        )
