"""LAN-адреси сервера за `ip -j -4 addr`."""

import subprocess  # noqa: S404 — виклик системної утиліти ip

from application.ports.setup import LanAddress


def parse_ip_addr(output: str) -> list[LanAddress]:
    raise NotImplementedError


class IpNetwork:
    def lan_addresses(self) -> list[LanAddress]:
        raise NotImplementedError


_ = subprocess
