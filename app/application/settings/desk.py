"""Налаштування з бази: читання для тих, хто їх виконує, і зміна з перевіркою."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, time
from typing import Protocol

from application.ports.clock import Clock
from application.ports.job_queue import JsonValue
from application.ports.settings import SettingsUnitOfWork


@dataclass(frozen=True, slots=True, kw_only=True)
class AppSettings:
    """Чинні налаштування. Ключа в базі нема — діє типове значення."""

    disabled_trackers: frozenset[str]
    wait_times: tuple[time, ...]
    series_times: tuple[time, ...]
    timezone: str
    remux: bool
    remux_dv: bool
    # Коли людина востаннє міняла час (чи зону) розкладу; слоти до цього моменту не наздоганяють.
    wait_since: datetime | None
    series_since: datetime | None


class CurrentSettings(Protocol):
    async def current(self) -> AppSettings: ...


@dataclass(frozen=True, kw_only=True)
class SettingsDesk:
    uow: Callable[[], SettingsUnitOfWork]
    clock: Clock

    async def import_env(self, values: Mapping[str, JsonValue]) -> None:
        """Переносить значення зі `slate.env` лише для ключів, яких у базі ще нема."""
        raise NotImplementedError

    async def current(self) -> AppSettings:
        raise NotImplementedError

    async def change(self, values: Mapping[str, object]) -> None:
        """Усе або нічого. Неправильне значення — `InvalidValue` з поясненням, база не змінюється."""
        raise NotImplementedError
