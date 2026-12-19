"""LAN-адреси сервера за `ip -j -4 addr`."""

import ipaddress
import json
import subprocess
from collections.abc import Callable

from application.ports.setup import LanAddress
from application.setup.wizard import SetupError

# valid_life_time = нескінченний (4294967295) — адреса закріплена вручну; скінченний — видана на строк (DHCP).
_FOREVER = 4294967295


def parse_ip_addr(output: str) -> list[LanAddress]:
    found: list[LanAddress] = []
    for interface in json.loads(output):
        for info in interface.get("addr_info", []):
            if info.get("family") != "inet" or info.get("scope") != "global":
                continue
            address = ipaddress.ip_address(info["local"])
            if address.is_loopback or address.is_link_local:
                continue
            lifetime = info.get("valid_life_time", _FOREVER)
            found.append(
                LanAddress(
                    str(address),
                    int(info["prefixlen"]),
                    lifetime != _FOREVER,
                    str(interface.get("ifname", "")),
                )
            )
    return found


def run_ip(args: list[str]) -> str:
    try:
        result = subprocess.run(  # noqa: S603 — фіксований набір аргументів
            ["ip", *args],  # noqa: S607
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise SetupError(f"Не вдалося прочитати адреси командою ip: {error}") from error
    return result.stdout


class IpNetwork:
    def __init__(self, run: Callable[[list[str]], str] = run_ip) -> None:
        self._run = run

    def lan_addresses(self) -> list[LanAddress]:
        return parse_ip_addr(self._run(["-j", "-4", "addr", "show", "scope", "global"]))

    def default_route_address(self) -> LanAddress | None:
        """Перша адреса інтерфейсу типового маршруту з найменшою метрикою (Docker і VPN типового маршруту не мають)."""
        routes = json.loads(self._run(["-j", "-4", "route", "show", "default"]))
        for route in sorted(routes, key=lambda item: int(item.get("metric", 0))):
            for address in self.lan_addresses():
                if address.interface == route.get("dev"):
                    return address
        return None
