"""Налаштування майстра `slate setup`, що живуть у базі (docs/setup.md#налаштування-в-базі)."""

import asyncio
import os
from collections.abc import Awaitable, Callable, Mapping
from unittest import mock

from sqlalchemy.exc import SQLAlchemyError

from application.ports.job_queue import JsonValue
from application.settings.desk import SettingsDesk
from application.setup.wizard import SetupError
from bootstrap.settings import DatabaseSettings
from domain.settings.values import (
    DOWNLOAD_LIMIT_GB,
    REMUX_DV,
    TIMEZONE,
    TV_DOLBY_VISION,
    TV_MAX_MBPS,
)
from infrastructure.clock import SystemClock
from infrastructure.db.engine import create_engine
from infrastructure.db.migrate import upgrade
from infrastructure.db.unit_of_work import unit_of_work_factory


def _flag(raw: str) -> bool:
    return raw.strip().lower() == "true"


# Ключ файлу налаштувань → ключ у базі й перетворення відповіді майстра (рядка) на значення в базі.

_TO_DATABASE: dict[str, tuple[str, Callable[[str], object]]] = {
    "SLATE_TIMEZONE": (TIMEZONE, str),
    "SLATE_DOWNLOAD_LIMIT_GB": (DOWNLOAD_LIMIT_GB, int),
    "SLATE_TV_DOLBY_VISION": (TV_DOLBY_VISION, _flag),
    "SLATE_TV_MAX_MBPS": (TV_MAX_MBPS, int),
    "SLATE_REMUX_DV_CONVERT": (REMUX_DV, _flag),
}
_FROM_DATABASE = {db_key: key for key, (db_key, _) in _TO_DATABASE.items()}


def _text(value: object) -> str:
    return str(value).lower() if isinstance(value, bool) else str(value)


class DatabaseSettingsStore:
    """`env` читає `slate.env` при кожному виклику: з нього береться адреса бази. Перед читанням і записом
    база доводиться до останньої міграції: на свіжому сервері таблиці налаштувань ще може не бути."""

    keys = frozenset(_TO_DATABASE)

    def __init__(self, env: Callable[[], Mapping[str, str]]) -> None:
        self._env = env

    def read(self) -> Mapping[str, str]:
        stored = self._run(_stored)
        return {
            _FROM_DATABASE[key]: _text(value)
            for key, value in stored.items()
            if key in _FROM_DATABASE
        }

    def update(self, values: Mapping[str, str]) -> None:
        converted: dict[str, object] = {}
        for key, raw in values.items():
            db_key, convert = _TO_DATABASE[key]
            try:
                converted[db_key] = convert(raw)
            except ValueError:
                raise SetupError(f"Значення {key}={raw} не підходить") from None
        self._run(lambda desk: _change(desk, converted))

    def _run[T](self, action: Callable[[SettingsDesk], Awaitable[T]]) -> T:
        with mock.patch.dict(os.environ, dict(self._env())):
            try:
                return asyncio.run(_with_desk(action))
            except (SQLAlchemyError, OSError) as error:
                # Адреса бази містить пароль: у повідомленні лише тип помилки.
                raise SetupError(
                    f"База slate не відповідає ({type(error).__name__}): перевір SLATE_DATABASE_URL і службу postgresql"
                ) from None


async def _stored(desk: SettingsDesk) -> Mapping[str, JsonValue]:
    return await desk.stored()


async def _change(desk: SettingsDesk, values: Mapping[str, object]) -> None:
    await desk.change(values)


async def _with_desk[T](action: Callable[[SettingsDesk], Awaitable[T]]) -> T:
    engine = create_engine(DatabaseSettings().database_url.get_secret_value())
    try:
        await upgrade(engine)
        desk = SettingsDesk(uow=unit_of_work_factory(engine), clock=SystemClock())
        return await action(desk)
    finally:
        await engine.dispose()
