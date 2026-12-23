"""Що з `slate.env` переходить у базу при першому оновленні: лише чинні значення, решта — типові."""

from application.ports.job_queue import JsonValue
from bootstrap.settings import Settings
from domain.settings.values import (
    DOWNLOAD_LIMIT_GB,
    REMUX_DV,
    SERIES_TIMES,
    TIMEZONE,
    TV_DOLBY_VISION,
    TV_MAX_MBPS,
)


def env_seed(settings: Settings) -> dict[str, JsonValue]:
    """Трекерів, часу листа й авторемуксу у `slate.env` не було: для них діють типові значення.

    Ліміт місця й профіль ТВ там були; не задані — це 70 ГБ, Dolby Vision є, 150 Мбіт/с (типові `Settings`).
    """
    return {
        SERIES_TIMES: [f"{at:%H:%M}" for at in settings.series_check_times],
        TIMEZONE: settings.timezone,
        REMUX_DV: settings.remux_dv_convert,
        DOWNLOAD_LIMIT_GB: settings.download_limit_gb,
        TV_DOLBY_VISION: settings.tv_dolby_vision,
        TV_MAX_MBPS: settings.tv_max_mbps,
    }
