"""Налаштування з бази: читання для тих, хто їх виконує, і зміна з перевіркою."""

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Protocol

from application.ports.clock import Clock
from application.ports.job_queue import JsonValue
from application.ports.settings import SettingsUnitOfWork, StoredSetting
from domain.settings.errors import SettingsChanged
from domain.settings.values import (
    DEFAULT_DOWNLOAD_LIMIT_GB,
    DEFAULT_LANGUAGES,
    DEFAULT_MIN_QUALITY,
    DEFAULT_TIMES,
    DEFAULT_TIMEZONE,
    DEFAULT_TV_MAX_MBPS,
    DOWNLOAD_LIMIT_GB,
    LANGUAGES,
    MIN_QUALITY,
    REMUX,
    REMUX_DV,
    SCREENERS,
    SERIES_TIMES,
    TIMEZONE,
    TRACKERS_OFF,
    TV_DOLBY_VISION,
    TV_MAX_MBPS,
    WAIT_TIMES,
    parse_flag,
    parse_languages,
    parse_positive_int,
    parse_quality,
    parse_times,
    parse_timezone,
    parse_trackers,
)
from domain.shared.errors import InvalidValue


@dataclass(frozen=True, slots=True, kw_only=True)
class AppSettings:
    """Чинні налаштування. Ключа в базі нема — діє типове значення."""

    disabled_trackers: frozenset[str] = frozenset()
    wait_times: tuple[time, ...] = DEFAULT_TIMES
    series_times: tuple[time, ...] = DEFAULT_TIMES
    timezone: str = DEFAULT_TIMEZONE
    remux: bool = True
    remux_dv: bool = False
    download_limit_gb: int = DEFAULT_DOWNLOAD_LIMIT_GB
    tv_dolby_vision: bool = True
    tv_max_mbps: int = DEFAULT_TV_MAX_MBPS
    languages: tuple[str, ...] = DEFAULT_LANGUAGES
    min_quality: str = DEFAULT_MIN_QUALITY
    screeners: bool = False
    # Коли людина востаннє міняла час (чи зону) розкладу; слоти до цього моменту не наздоганяють.
    wait_since: datetime | None = None
    series_since: datetime | None = None


class CurrentSettings(Protocol):
    async def current(self) -> AppSettings: ...


@dataclass(frozen=True, slots=True)
class FixedSettings:
    """Незмінні налаштування без бази: для тих, кому зміна не потрібна."""

    value: AppSettings = field(default_factory=AppSettings)

    async def current(self) -> AppSettings:
        return self.value


def _times_json(times: tuple[time, ...]) -> list[str]:
    return [f"{at:%H:%M}" for at in times]


_PARSERS: dict[str, Callable[[str, object], JsonValue]] = {
    WAIT_TIMES: lambda key, raw: _times_json(parse_times(key, raw, unique=True)),
    SERIES_TIMES: lambda key, raw: _times_json(parse_times(key, raw, unique=True)),
    TIMEZONE: lambda _, raw: parse_timezone(raw),
    REMUX: parse_flag,
    REMUX_DV: parse_flag,
    TV_DOLBY_VISION: parse_flag,
    DOWNLOAD_LIMIT_GB: parse_positive_int,
    TV_MAX_MBPS: parse_positive_int,
    TRACKERS_OFF: lambda _, raw: sorted(parse_trackers(raw)),
    SCREENERS: parse_flag,
    LANGUAGES: lambda _, raw: list(parse_languages(raw)),
    MIN_QUALITY: lambda _, raw: parse_quality(raw),
}


def _parse(key: str, raw: object) -> JsonValue:
    """Значення в тому вигляді, в якому воно лежить у базі."""
    parser = _PARSERS.get(key)
    if parser is None:
        raise InvalidValue(key, f"Невідоме налаштування: {key}")
    return parser(key, raw)


def as_json(current: AppSettings) -> dict[str, JsonValue]:
    """Дванадцять налаштувань у тому вигляді, в якому вони лежать у базі й їдуть у відповіді API."""
    return {
        TRACKERS_OFF: sorted(current.disabled_trackers),
        WAIT_TIMES: _times_json(current.wait_times),
        SERIES_TIMES: _times_json(current.series_times),
        TIMEZONE: current.timezone,
        REMUX: current.remux,
        REMUX_DV: current.remux_dv,
        DOWNLOAD_LIMIT_GB: current.download_limit_gb,
        TV_DOLBY_VISION: current.tv_dolby_vision,
        TV_MAX_MBPS: current.tv_max_mbps,
        LANGUAGES: list(current.languages),
        MIN_QUALITY: current.min_quality,
        SCREENERS: current.screeners,
    }


def revision_of(current: AppSettings) -> str:
    """Відбиток чинних значень: правка зі старим відбитком означає, що налаштування вже змінили."""
    text = json.dumps(as_json(current), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _latest(*moments: datetime | None) -> datetime | None:
    known = [moment for moment in moments if moment is not None]
    return max(known) if known else None


def _read(stored: Mapping[str, StoredSetting]) -> AppSettings:
    def value(key: str, default: JsonValue) -> JsonValue:
        return stored[key].value if key in stored else default

    def changed(key: str) -> datetime | None:
        return stored[key].changed_at if key in stored else None

    return AppSettings(
        disabled_trackers=parse_trackers(value(TRACKERS_OFF, [])),
        wait_times=parse_times(
            WAIT_TIMES, value(WAIT_TIMES, _times_json(DEFAULT_TIMES))
        ),
        series_times=parse_times(
            SERIES_TIMES, value(SERIES_TIMES, _times_json(DEFAULT_TIMES))
        ),
        timezone=parse_timezone(value(TIMEZONE, DEFAULT_TIMEZONE)),
        remux=parse_flag(REMUX, value(REMUX, True)),
        remux_dv=parse_flag(REMUX_DV, value(REMUX_DV, False)),
        download_limit_gb=parse_positive_int(
            DOWNLOAD_LIMIT_GB, value(DOWNLOAD_LIMIT_GB, DEFAULT_DOWNLOAD_LIMIT_GB)
        ),
        tv_dolby_vision=parse_flag(TV_DOLBY_VISION, value(TV_DOLBY_VISION, True)),
        tv_max_mbps=parse_positive_int(
            TV_MAX_MBPS, value(TV_MAX_MBPS, DEFAULT_TV_MAX_MBPS)
        ),
        languages=parse_languages(value(LANGUAGES, list(DEFAULT_LANGUAGES))),
        min_quality=parse_quality(value(MIN_QUALITY, DEFAULT_MIN_QUALITY)),
        screeners=parse_flag(SCREENERS, value(SCREENERS, False)),
        wait_since=_latest(changed(WAIT_TIMES), changed(TIMEZONE)),
        series_since=_latest(changed(SERIES_TIMES), changed(TIMEZONE)),
    )


@dataclass(frozen=True, kw_only=True)
class SettingsDesk:
    uow: Callable[[], SettingsUnitOfWork]
    clock: Clock

    async def import_env(self, values: Mapping[str, JsonValue]) -> None:
        """Переносить значення зі `slate.env` лише для ключів, яких у базі ще нема."""
        async with self.uow() as tx:
            await tx.settings.add_missing(values)
            await tx.commit()

    async def current(self) -> AppSettings:
        async with self.uow() as tx:
            return _read(await tx.settings.all())

    async def stored(self) -> Mapping[str, JsonValue]:
        """Лише збережені в базі значення (без типових): так майстер бачить, що вже задано."""
        async with self.uow() as tx:
            return {key: item.value for key, item in (await tx.settings.all()).items()}

    async def change_if_unchanged(
        self, revision: str, values: Mapping[str, object]
    ) -> AppSettings:
        """Як `change`, але лише коли налаштування ще ті, що людина бачила (`revision_of`); інакше `SettingsChanged`.

        Записуються лише значення, що справді змінились: час розкладу не зсувається даремно.
        """
        checked = {key: _parse(key, raw) for key, raw in values.items()}
        async with self.uow() as tx:
            await tx.settings.lock()
            before = _read(await tx.settings.all())
            if revision_of(before) != revision:
                raise SettingsChanged
            known = as_json(before)
            await tx.settings.put(
                {key: raw for key, raw in checked.items() if known[key] != raw},
                self.clock.now(),
            )
            after = _read(await tx.settings.all())
            await tx.commit()
            return after

    async def change(self, values: Mapping[str, object]) -> None:
        """Усе або нічого. Неправильне значення — `InvalidValue` з поясненням, база не змінюється."""
        checked = {key: _parse(key, raw) for key, raw in values.items()}
        async with self.uow() as tx:
            await tx.settings.put(checked, self.clock.now())
            await tx.commit()
