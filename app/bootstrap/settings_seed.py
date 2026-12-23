"""Що з `slate.env` переходить у базу при першому оновленні: лише чинні значення, решта — типові."""

from application.ports.job_queue import JsonValue
from bootstrap.settings import Settings
from domain.settings.values import REMUX_DV, SERIES_TIMES, TIMEZONE


def env_seed(settings: Settings) -> dict[str, JsonValue]:
    """Трекерів, часу листа й авторемуксу у `slate.env` не було: для них діють типові значення."""
    return {
        SERIES_TIMES: [f"{at:%H:%M}" for at in settings.series_check_times],
        TIMEZONE: settings.timezone,
        REMUX_DV: settings.remux_dv_convert,
    }
