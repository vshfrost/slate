"""Налаштування пошуку й перегляду, що живуть у базі: ключі, типові значення, перевірка нових значень."""

import re
from collections.abc import Sequence
from datetime import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from domain.shared.errors import InvalidValue

TRACKERS_OFF = "disabled_trackers"
WAIT_TIMES = "wait_times"
SERIES_TIMES = "series_times"
TIMEZONE = "timezone"
REMUX = "remux"
REMUX_DV = "remux_dv"
DOWNLOAD_LIMIT_GB = "download_limit_gb"
TV_DOLBY_VISION = "tv_dolby_vision"
TV_MAX_MBPS = "tv_max_mbps"
LANGUAGES = "languages"
MIN_QUALITY = "min_quality"
SCREENERS = "screeners"

PAIR = 2
DEFAULT_TIMES = (time(9), time(18))
DEFAULT_TIMEZONE = "Europe/Kyiv"
DEFAULT_DOWNLOAD_LIMIT_GB = 70
DEFAULT_TV_MAX_MBPS = 150

_CLOCK = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def _clock(field: str, raw: str) -> time:
    found = _CLOCK.match(raw)
    if found is None:
        raise InvalidValue(
            field, f"Час «{raw}» не підходить: пиши його як ГГ:ХХ, наприклад 09:00"
        )
    return time(int(found[1]), int(found[2]))


def parse_times(field: str, raw: object) -> tuple[time, ...]:
    """`09:00,18:00` чи список таких рядків → час за зростанням без повторів."""
    if isinstance(raw, str):
        items: Sequence[object] = [item for item in raw.split(",") if item.strip()]
    elif isinstance(raw, list | tuple):
        items = raw
    else:
        raise InvalidValue(field, "Час задається рядком чи списком ГГ:ХХ")
    if not items:
        raise InvalidValue(field, "Потрібен хоча б один час, наприклад 09:00")
    times = set()
    for item in items:
        if not isinstance(item, str):
            raise InvalidValue(field, f"Час «{item}» не підходить: пиши його як ГГ:ХХ")
        times.add(_clock(field, item.strip()))
    return tuple(sorted(times))


def parse_pair(field: str, raw: object) -> tuple[time, time]:
    """Рівно два різні часи ГГ:ХХ: так задають щоденні перевірки у формі."""
    if not isinstance(raw, list | tuple) or len(raw) != PAIR:
        raise InvalidValue(field, "Потрібні два часи ГГ:ХХ, наприклад 09:00 і 18:00")
    first, *rest = parse_times(field, list(raw))
    if not rest:
        raise InvalidValue(field, "Вкажіть два різні часи")
    return first, rest[0]


def parse_timezone(raw: object) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise InvalidValue(
            TIMEZONE, "Часову зону задай назвою IANA, наприклад Europe/Kyiv"
        )
    name = raw.strip()
    try:
        ZoneInfo(name)
    except ZoneInfoNotFoundError, ValueError:
        raise InvalidValue(TIMEZONE, f"Невідома часова зона: {name}") from None
    return name


def parse_flag(field: str, raw: object) -> bool:
    if not isinstance(raw, bool):
        raise InvalidValue(field, "Очікується true або false")
    return raw


def parse_trackers(raw: object) -> frozenset[str]:
    if not isinstance(raw, list | tuple) or not all(
        isinstance(name, str) and name.strip() for name in raw
    ):
        raise InvalidValue(
            TRACKERS_OFF, "Вимкнені трекери задаються списком назв, як у Prowlarr"
        )
    return frozenset(name.strip() for name in raw)


def parse_positive_int(field: str, raw: object) -> int:
    """Ціле число більше нуля: `0`, від'ємне, дробове (`2.5`), текст і прапорець не підходять."""
    if isinstance(raw, bool) or not isinstance(raw, int) or raw <= 0:
        raise InvalidValue(
            field, f"Потрібне ціле число більше нуля, а не «{raw}»: наприклад 70"
        )
    return raw


def parse_languages(raw: object) -> tuple[str, ...]:
    raise NotImplementedError


def parse_quality(raw: object) -> str:
    raise NotImplementedError
