"""Налаштування з борди: читання для форми й збереження з перевіркою, спільною для всіх."""

from collections.abc import Mapping
from dataclasses import dataclass

from application.ports.media import IndexUnavailable, TrackerDirectory
from application.settings.desk import AppSettings, SettingsDesk, revision_of
from domain.settings.values import (
    REMUX,
    REMUX_DV,
    SERIES_TIMES,
    TRACKERS_OFF,
    WAIT_TIMES,
    parse_flag,
    parse_times,
    parse_trackers,
)
from domain.shared.errors import InvalidValue

TRACKERS_ARE_UNKNOWN = "Prowlarr не відповідає: трекери зараз не змінити"
NO_TRACKERS_LEFT = "Лишіть хоча б один трекер"
DV_NEEDS_REMUX = "Перетворення Dolby Vision доступне лише з ремуксом"


@dataclass(frozen=True, slots=True)
class SettingsForm:
    settings: AppSettings
    revision: str
    trackers: list[str] | None  # `None` — Prowlarr не відповів, перелік невідомий


def _same(name: str, other: str) -> bool:
    return name.casefold() == other.casefold()


@dataclass(frozen=True, kw_only=True)
class SettingsBoard:
    desk: SettingsDesk
    directory: TrackerDirectory

    async def show(self) -> SettingsForm:
        current = await self.desk.current()
        names = await self._names()
        if names is None:
            return SettingsForm(current, revision_of(current), None)
        # Вимкнений трекер, якого Prowlarr уже не віддає, лишається в переліку: його можна знову ввімкнути.
        shown = list(names)
        for off in sorted(current.disabled_trackers):
            if not any(_same(off, name) for name in shown):
                shown.append(off)
        shown.sort(key=str.casefold)
        return SettingsForm(current, revision_of(current), shown)

    async def save(self, revision: str, values: Mapping[str, object]) -> SettingsForm:
        """Усе або нічого. Хибне значення — `InvalidValue` з назвою поля, застаріла ревізія — `SettingsChanged`."""
        for key in (WAIT_TIMES, SERIES_TIMES):
            parse_times(key, values[key], unique=True)
        if not parse_flag(REMUX, values[REMUX]) and parse_flag(
            REMUX_DV, values[REMUX_DV]
        ):
            raise InvalidValue(REMUX_DV, DV_NEEDS_REMUX)
        if TRACKERS_OFF in values:
            await self._check_trackers(parse_trackers(values[TRACKERS_OFF]))
        await self.desk.change_if_unchanged(revision, values)
        return await self.show()

    async def _check_trackers(self, off: frozenset[str]) -> None:
        names = await self._names()
        if names is None:
            raise InvalidValue(TRACKERS_OFF, TRACKERS_ARE_UNKNOWN)
        if names and all(any(_same(name, one) for one in off) for name in names):
            raise InvalidValue(TRACKERS_OFF, NO_TRACKERS_LEFT)

    async def _names(self) -> list[str] | None:
        try:
            return await self.directory.names()
        except IndexUnavailable:
            return None
