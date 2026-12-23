"""Налаштування пошуку й перегляду, що живуть у базі: ключі, типові значення, перевірка нових значень."""

from datetime import time

TRACKERS_OFF = "disabled_trackers"
WAIT_TIMES = "wait_times"
SERIES_TIMES = "series_times"
TIMEZONE = "timezone"
REMUX = "remux"
REMUX_DV = "remux_dv"

DEFAULT_TIMEZONE = "Europe/Kyiv"


def parse_times(field: str, raw: object) -> tuple[time, ...]:
    """`09:00,18:00` чи список таких рядків → час за зростанням без повторів."""
    raise NotImplementedError


def parse_timezone(raw: object) -> str:
    raise NotImplementedError


def parse_flag(field: str, raw: object) -> bool:
    raise NotImplementedError


def parse_trackers(raw: object) -> frozenset[str]:
    raise NotImplementedError
