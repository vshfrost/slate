"""Налаштування пошуку й перегляду на борді: `GET` і `PUT /board/settings`.

Налаштування спільні для всіх. `revision` у відповіді — відбиток прочитаних значень: `PUT` зі старим відбитком
дістає 409 `settings_changed`, і людина перечитує, що змінилося. Токенів, ключів і паролів у відповіді нема.
"""

from typing import Any

from fastapi import APIRouter, FastAPI
from pydantic import BaseModel, ConfigDict, StrictBool

from application.settings.board import SettingsBoard, SettingsForm
from domain.settings.values import (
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
)


class SettingsBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: str
    wait_times: list[str]
    series_times: list[str]
    timezone: str
    remux: StrictBool
    remux_dv: StrictBool
    tv_dolby_vision: StrictBool
    # Ціле число більше нуля; тип не звужено, щоб хибне значення дістало пояснення, а не відповідь валідатора запиту.
    download_limit_gb: object
    tv_max_mbps: object
    # Так само не звужено: хибні мови чи якість дістають пояснення біля поля.
    languages: object
    min_quality: object
    screeners: StrictBool
    # Не надіслано — трекери не змінюються (їхній перелік борда може не знати, коли Prowlarr мовчить).
    disabled_trackers: list[str] | None = None


def _shown(form: SettingsForm) -> dict[str, Any]:
    current = form.settings
    return {
        "revision": form.revision,
        "settings": {
            "disabled_trackers": sorted(current.disabled_trackers),
            "wait_times": [f"{at:%H:%M}" for at in current.wait_times],
            "series_times": [f"{at:%H:%M}" for at in current.series_times],
            "timezone": current.timezone,
            "remux": current.remux,
            "remux_dv": current.remux_dv,
            "download_limit_gb": current.download_limit_gb,
            "tv_dolby_vision": current.tv_dolby_vision,
            "tv_max_mbps": current.tv_max_mbps,
            "languages": list(current.languages),
            "min_quality": current.min_quality,
            "screeners": current.screeners,
        },
        "trackers": form.trackers,
    }


def install_board_settings(app: FastAPI, *, board: SettingsBoard) -> None:
    router = APIRouter(prefix="/board/settings", tags=["board-settings"])

    @router.get("")
    async def show() -> dict[str, Any]:
        return _shown(await board.show())

    @router.put("")
    async def save(body: SettingsBody) -> dict[str, Any]:
        values: dict[str, object] = {
            WAIT_TIMES: body.wait_times,
            SERIES_TIMES: body.series_times,
            TIMEZONE: body.timezone,
            REMUX: body.remux,
            REMUX_DV: body.remux_dv,
            TV_DOLBY_VISION: body.tv_dolby_vision,
            DOWNLOAD_LIMIT_GB: body.download_limit_gb,
            TV_MAX_MBPS: body.tv_max_mbps,
            LANGUAGES: body.languages,
            MIN_QUALITY: body.min_quality,
            SCREENERS: body.screeners,
        }
        if body.disabled_trackers is not None:
            values[TRACKERS_OFF] = body.disabled_trackers
        return _shown(await board.save(body.revision, values))

    app.include_router(router)
