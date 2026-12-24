"""Порт сховища налаштувань: ключ → значення, коли змінено востаннє."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from application.ports.job_queue import JsonValue
from application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredSetting:
    value: JsonValue
    changed_at: datetime | None  # None — перенесено зі `slate.env`, людина не змінювала


class SettingsRepository(Protocol):
    async def all(self) -> Mapping[str, StoredSetting]: ...

    async def add_missing(self, values: Mapping[str, JsonValue]) -> None:
        """Додає лише ті ключі, яких ще нема; наявні не чіпає."""
        ...

    async def put(self, values: Mapping[str, JsonValue], at: datetime) -> None: ...

    async def lock(self) -> None:
        """Чекає, поки інша правка налаштувань завершиться; зняття — кінець транзакції."""
        ...


class SettingsUnitOfWork(UnitOfWork, Protocol):
    @property
    def settings(self) -> SettingsRepository: ...
