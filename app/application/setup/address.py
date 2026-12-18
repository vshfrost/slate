"""Зміна IP сервера: адреса стрімів у налаштуваннях і в `.strm` оновлюється сама."""

from collections.abc import Callable

from application.ports.setup import (
    Firewall,
    Network,
    ServiceRestart,
    SettingsFile,
    StrmFiles,
)


class RefreshAddress:
    def __init__(  # noqa: PLR0913, PLR0917 — порти однієї дії
        self,
        network: Network,
        settings: SettingsFile,
        strm: StrmFiles,
        firewall: Firewall,
        services: ServiceRestart,
        say: Callable[[str], None],
    ) -> None:
        self._network = network
        self._settings = settings
        self._strm = strm
        self._firewall = firewall
        self._services = services
        self._say = say

    def execute(self) -> None:
        raise NotImplementedError
