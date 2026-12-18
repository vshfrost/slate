"""Збирання `slate doctor`: справжні адаптери; тести підміняють HTTP, systemctl і root."""

import os
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from application.doctor.run import Probes
from application.ports.doctor import Database
from application.ports.setup import Network
from infrastructure.doctor.database import AlembicDatabase
from infrastructure.doctor.machine import LocalMachine
from infrastructure.doctor.services import (
    JellyfinLibraries,
    ProwlarrIndexers,
    QBittorrentUsage,
    TelegramBotProbe,
    WebInternet,
)
from infrastructure.setup.jellyfin_plugins import JellyfinPluginsApi
from infrastructure.setup.network import IpNetwork
from infrastructure.setup.qbittorrent import run_systemctl
from infrastructure.setup.torrserver import TorrServerWebApi

_PLUGINS_TIMEOUT = 5.0


def build_probes(  # noqa: PLR0913 — підміни для тестів
    env_file: str,
    *,
    urlopen: Callable[..., Any] | None = None,
    systemctl: Callable[[list[str]], str] | None = None,
    geteuid: Callable[[], int] | None = None,
    network: Network | None = None,
    database: Database | None = None,
) -> Probes:
    opener = urlopen or urllib.request.urlopen
    return Probes(
        machine=LocalMachine(
            Path(env_file),
            systemctl=systemctl or run_systemctl,
            geteuid=geteuid or os.geteuid,
        ),
        network=network or IpNetwork(),
        database=database or AlembicDatabase(),
        # Одна спроба: doctor має швидко сказати, що сервіс мовчить (майстер чекає до 10 спроб).
        torrserver=TorrServerWebApi(urlopen=opener, attempts=1),
        downloads=QBittorrentUsage(opener),
        prowlarr=ProwlarrIndexers(opener),
        jellyfin=JellyfinLibraries(opener),
        plugins=JellyfinPluginsApi(
            urlopen=opener, attempts=1, timeout=_PLUGINS_TIMEOUT
        ),
        internet=WebInternet(opener),
        telegram=TelegramBotProbe(opener),
    )
