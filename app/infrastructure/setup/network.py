"""LAN-адреси сервера за `ip -j -4 addr`."""

import ipaddress
import json
import subprocess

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
                LanAddress(str(address), int(info["prefixlen"]), lifetime != _FOREVER)
            )
    return found


class IpNetwork:
    def lan_addresses(self) -> list[LanAddress]:
        try:
            result = subprocess.run(
                ["ip", "-j", "-4", "addr", "show", "scope", "global"],  # noqa: S607
                capture_output=True,
                text=True,
                check=True,
            )
        except (OSError, subprocess.CalledProcessError) as error:
            raise SetupError(
                f"Не вдалося прочитати адреси командою ip: {error}"
            ) from error
        return parse_ip_addr(result.stdout)
