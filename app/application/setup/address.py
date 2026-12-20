"""Зміна IP сервера: адреса стрімів у налаштуваннях і в `.strm` оновлюється сама."""

import ipaddress
from collections.abc import Callable

from application.ports.setup import (
    Firewall,
    FirewallRule,
    LibraryRefresh,
    Network,
    ServiceRestart,
    SettingsFile,
    StrmFiles,
)
from application.setup.steps import (
    JELLYFIN_PORT,
    LAN_CIDR,
    LAN_IP,
    STREAM_BASE_URL,
    STRM_DIR,
    TORRSERVER_PORT,
    replace_url_host,
)
from application.setup.wizard import SetupError


class RefreshAddress:
    """Запускається від root за таймером: `slate.env` належить root, служби slate його змінити не можуть."""

    def __init__(  # noqa: PLR0913, PLR0917 — порти однієї дії
        self,
        network: Network,
        settings: SettingsFile,
        strm: StrmFiles,
        firewall: Firewall,
        services: ServiceRestart,
        jellyfin: LibraryRefresh,
        say: Callable[[str], None],
    ) -> None:
        self._network = network
        self._settings = settings
        self._strm = strm
        self._firewall = firewall
        self._services = services
        self._jellyfin = jellyfin
        self._say = say

    def execute(self) -> None:
        values = self._settings.read()
        old = values.get(LAN_IP)
        if not old:
            return  # slate ще не налаштований майстром
        try:
            found = self._network.default_route_address()
        except SetupError:
            found = None
        if found is None:
            self._say("Мережі зараз нема: адреси стрімів лишаються як є.")
            return
        new = found.address
        if new == old:
            return
        cidr = str(ipaddress.ip_interface(f"{new}/{found.prefix}").network)
        changes = {LAN_IP: new, LAN_CIDR: cidr}
        base = values.get(STREAM_BASE_URL)
        moved_base = replace_url_host(base, old, new) if base else None
        if moved_base:
            changes[STREAM_BASE_URL] = moved_base
        self._settings.update(changes)
        self._say(f"IP сервера змінився: {old} → {new}.")
        if cidr != values.get(LAN_CIDR):
            self._allow(cidr)
        strm_dir = values.get(STRM_DIR)
        if strm_dir:
            count = self._strm.replace_host(strm_dir, old, new)
            self._say(f"Оновлено файлів .strm: {count}.")
        if moved_base:
            self._services.restart()
            self._say("Служби slate перезапущено з новою адресою стрімів.")

    def _allow(self, cidr: str) -> None:
        settings = self._settings.read()
        for key in (JELLYFIN_PORT, TORRSERVER_PORT):
            if not settings.get(key):
                continue
            rule = FirewallRule(cidr, int(settings[key]))
            if not self._firewall.has_rule(rule):
                self._firewall.allow(rule)
                self._say(f"Додано правило ufw: {rule.port}/tcp з {cidr}")
