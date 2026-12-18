"""`slate doctor`: перевіряє встановлений slate, його сервіси й зв'язки. Нічого не змінює."""

from dataclasses import dataclass

from application.doctor.report import Report
from application.ports.doctor import (
    Database,
    Downloads,
    Internet,
    JellyfinAdmin,
    Machine,
    Prowlarr,
    TelegramProbe,
)
from application.ports.setup import JellyfinPlugins, Network, TorrServerApi


@dataclass(frozen=True, slots=True)
class Probes:
    machine: Machine
    network: Network
    database: Database
    torrserver: TorrServerApi
    downloads: Downloads
    prowlarr: Prowlarr
    jellyfin: JellyfinAdmin
    plugins: JellyfinPlugins
    internet: Internet
    telegram: TelegramProbe


class Doctor:
    def __init__(self, probes: Probes) -> None:
        self._probes = probes

    def run(self) -> Report:
        raise NotImplementedError
