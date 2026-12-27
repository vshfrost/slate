"""Кабінет: що показати про slate. Лише читання; збій сервісу не ламає решту, а потрапляє в `problems`."""

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from application.ports.account import (
    Reach,
    ServiceProbe,
    TelegramDirectory,
    TelegramUnavailable,
)
from application.ports.clock import Clock
from application.ports.torrents import Downloads, TorrentsUnavailable
from application.ports.viewing import ViewingUnitOfWork
from application.qbittorrent_board.board import COMMAND as QBITTORRENT_COMMAND
from application.settings.desk import AppSettings, CurrentSettings
from application.settings.profile import CurrentProfile
from domain.jobs.cron import next_daily
from domain.releases.ownership import DOWNLOAD_CATEGORY

TELEGRAM_COMMAND = "slate setup telegram"

OK = "ok"
DOWN = "down"
NOT_CONFIGURED = "not_configured"
LOGIN_REQUIRED = "login_required"
LABELS = {
    OK: "працює",
    DOWN: "не відповідає",
    NOT_CONFIGURED: "не налаштовано",
    LOGIN_REQUIRED: "потрібен вхід",
}
SERVICES = (
    ("jellyfin", "Jellyfin"),
    ("torrserver", "TorrServer"),
    ("prowlarr", "Prowlarr"),
    ("qbittorrent", "qBittorrent"),
)
_DOWN_ADVICE = "Перевірте службу на сервері: sudo systemctl status {unit}"
_UNITS = {
    "jellyfin": "jellyfin",
    "torrserver": "torrserver",
    "prowlarr": "prowlarr",
    "qbittorrent": "qbittorrent-nox",
}
_NOT_CONFIGURED_ADVICE = {
    "jellyfin": "Задайте ключ Jellyfin на сервері: slate setup jellyfin",
    "prowlarr": "Задайте ключ Prowlarr (SLATE_PROWLARR_API_KEY у slate.env) і перезапустіть slate; що бракує, покаже slate doctor",
    "qbittorrent": f"Задайте пароль qBittorrent на сервері: {QBITTORRENT_COMMAND}",
}
_LOGIN_ADVICE = {
    "jellyfin": "Jellyfin не прийняв ключ: створіть новий і задайте його командою slate setup jellyfin",
    "prowlarr": "Prowlarr не прийняв ключ: перегляньте його в Prowlarr (Settings → General) і задайте в slate.env",
    "qbittorrent": f"qBittorrent не прийняв пароль: задайте його знову командою {QBITTORRENT_COMMAND}",
}
_TELEGRAM_DOWN_ADVICE = (
    "Перевірте інтернет на сервері й чи діє токен бота: slate doctor"
)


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
class ServiceStatus:
    id: str
    name: str
    state: str
    advice: str | None  # що зробити; `None`, коли сервіс працює


@dataclass(frozen=True, slots=True)
class AccountView:
    version: str
    settings: AppSettings
    telegram: Telegram
    disk: Disk | None  # `None` — qBittorrent не відповів
    next_wait: datetime  # наступна перевірка листа очікування, у поясі налаштувань
    next_series: datetime  # наступна перевірка нових серій
    statuses: list[ServiceStatus]
    problems: list[Problem] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class AccountDesk:
    version: str
    profile: CurrentProfile
    settings: CurrentSettings
    downloads: Downloads
    viewing: Callable[[], ViewingUnitOfWork]
    # `None` — свого бота Telegram нема (канал не вибрано).
    telegram: TelegramDirectory | None
    clock: Clock
    # Проба кожного сервісу за id (`jellyfin`, `torrserver`, `prowlarr`, `qbittorrent`); `None` — не налаштовано.
    probes: Mapping[str, ServiceProbe | None]

    async def view(self) -> AccountView:
        problems: list[Problem] = []
        disk = await self._disk(problems)
        telegram = await self._telegram(problems)
        current = await self.settings.current()
        zone, now = ZoneInfo(current.timezone), self.clock.now()
        return AccountView(
            version=self.version,
            settings=current,
            telegram=telegram,
            disk=disk,
            next_wait=next_daily(current.wait_times, now, zone),
            next_series=next_daily(current.series_times, now, zone),
            statuses=await self._statuses(telegram),
            problems=problems,
        )

    async def _statuses(self, telegram: Telegram) -> list[ServiceStatus]:
        reached = await asyncio.gather(
            *(self._reach(key) for key, _ in SERVICES), return_exceptions=False
        )
        found = [
            _status(key, name, state)
            for (key, name), state in zip(SERVICES, reached, strict=True)
        ]
        found.append(_telegram_status(telegram))
        return found

    async def _reach(self, key: str) -> str:
        probe = self.probes.get(key)
        if probe is None:
            return NOT_CONFIGURED
        try:
            reach = await probe.reach()
        except Exception:
            return DOWN
        return (
            LOGIN_REQUIRED
            if reach is Reach.LOGIN
            else (OK if reach is Reach.OK else DOWN)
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


def _status(key: str, name: str, state: str) -> ServiceStatus:
    advice = {
        OK: None,
        DOWN: _DOWN_ADVICE.format(unit=_UNITS[key]),
        NOT_CONFIGURED: _NOT_CONFIGURED_ADVICE.get(key),
        LOGIN_REQUIRED: _LOGIN_ADVICE.get(key),
    }[state]
    return ServiceStatus(key, name, state, advice)


def _telegram_status(telegram: Telegram) -> ServiceStatus:
    if not telegram.connected:
        return ServiceStatus(
            "telegram",
            "Telegram",
            NOT_CONFIGURED,
            f"Підключіть бота на сервері: {TELEGRAM_COMMAND}",
        )
    if telegram.group is None:
        return ServiceStatus("telegram", "Telegram", DOWN, _TELEGRAM_DOWN_ADVICE)
    return ServiceStatus("telegram", "Telegram", OK, None)
