"""Порт веб-інтерфейсу qBittorrent: записаний у встановленні або вільний для нового."""

import re
from collections.abc import Collection

from application.install import service_units as units
from application.install.envfile import setting
from application.ports.host import Host, ListeningProcess

PORT_KEY = "SLATE_QBIT_PORT"
_UNIT_PORT = re.compile(r"--webui-port=(\d+)")
_CANDIDATES = range(units.QBITTORRENT_PORT + 1, 8200)
# API slate й проксі Prowlarr та qBittorrent: типові порти й ключі, якими їх змінюють.
_SLATE_PORTS = (8000, 8092, 8093)
_SLATE_PORT_KEYS = (
    "SLATE_API_PORT",
    "SLATE_PROWLARR_PROXY_PORT",
    "SLATE_QBIT_PROXY_PORT",
)


def installed_port(settings: str, unit: str) -> int | None:
    """Порт, вибраний раніше: із налаштувань, інакше з наявного юніта."""
    stored = setting(settings, PORT_KEY)
    if stored and stored.isdecimal():
        return int(stored)
    found = _UNIT_PORT.search(unit)
    return int(found.group(1)) if found else None


def free_port(host: Host, settings: str, service_ports: Collection[int]) -> int | None:
    """Перший вільний порт, не зайнятий жодною службою slate, навіть ще не запущеною."""
    configured = (setting(settings, key) or "" for key in _SLATE_PORT_KEYS)
    reserved = {*service_ports, *_SLATE_PORTS}
    reserved.update(int(value) for value in configured if value.isdecimal())
    return next(
        (
            port
            for port in _CANDIDATES
            if port not in reserved and host.port_owner(port) is None
        ),
        None,
    )


def foreign_owner(host: Host, port: int) -> ListeningProcess | None:
    owner = host.port_owner(port)
    return None if owner is None or owner.name == "qbittorrent-nox" else owner
