"""Ліміт місця й профіль ТВ для use case-ів у тестах: функції повертають іменовані аргументи конструктора.

`desk` — налаштування сценарію в базі; без нього діють типові значення, а `values` (ключі як в `AppSettings`) їх міняють.
"""

from dataclasses import replace
from typing import Any

from application.settings.desk import SettingsDesk
from domain.releases.chain_profile import ChainConfig, load_chain_config
from domain.viewing.advisor import AdvisorConfig, load_advisor_config

GB = 1024**3


def _chain(values: dict[str, Any]) -> ChainConfig:
    return replace(
        load_chain_config({}),
        dv=values.get("tv_dolby_vision", True),
        link_mbps=values.get("tv_max_mbps", 150),
    )


def _advisor(values: dict[str, Any]) -> AdvisorConfig:
    return replace(load_advisor_config({}), client_mbps=_chain(values).link_mbps)


def search_profile(desk: SettingsDesk | None = None, **values: Any) -> dict[str, Any]:
    """Для `RunSearch` і `CheckFile`."""
    return {
        "chain": _chain(values),
        "advisor": _advisor(values),
        "space_bytes": values.get("download_limit_gb", 70) * GB,
    }


def chain_profile(desk: SettingsDesk | None = None, **values: Any) -> dict[str, Any]:
    """Для `CheckWaiting` і `StartTorrentFile`."""
    return {"chain": _chain(values)}


def measure_profile(desk: SettingsDesk | None = None, **values: Any) -> dict[str, Any]:
    """Для `MeasureTorrentFile`."""
    return {
        "advisor": _advisor(values),
        "space_bytes": values.get("download_limit_gb", 70) * GB,
    }


def limit_profile(desk: SettingsDesk | None = None, **values: Any) -> dict[str, Any]:
    """Для `DownloadRelease` і `TorrentFileDesk`."""
    return {"limit_bytes": values.get("download_limit_gb", 70) * GB}
