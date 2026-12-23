"""Ліміт місця й профіль ТВ для use case-ів у тестах: функції повертають іменовані аргументи конструктора.

`desk` — налаштування сценарію в базі, вони читаються щоразу; без нього діють типові значення, а `values`
(ключі як в `AppSettings`) їх міняють.
"""

from typing import Any

from application.settings.desk import AppSettings, CurrentSettings, FixedSettings
from application.settings.profile import LiveProfile


def _profile(desk: CurrentSettings | None, values: dict[str, Any]) -> dict[str, Any]:
    return {"profile": LiveProfile(desk or FixedSettings(AppSettings(**values)))}


def search_profile(
    desk: CurrentSettings | None = None, **values: Any
) -> dict[str, Any]:
    """Для `RunSearch` і `CheckFile`."""
    return _profile(desk, values)


def chain_profile(desk: CurrentSettings | None = None, **values: Any) -> dict[str, Any]:
    """Для `CheckWaiting` і `StartTorrentFile`."""
    return _profile(desk, values)


def measure_profile(
    desk: CurrentSettings | None = None, **values: Any
) -> dict[str, Any]:
    """Для `MeasureTorrentFile`."""
    return _profile(desk, values)


def limit_profile(desk: CurrentSettings | None = None, **values: Any) -> dict[str, Any]:
    """Для `DownloadRelease` і `TorrentFileDesk`."""
    return _profile(desk, values)
