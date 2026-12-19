"""Правила ufw."""

import subprocess
from collections.abc import Callable

from application.ports.setup import FirewallRule
from application.setup.wizard import SetupError


def run_ufw(args: list[str]) -> str:
    try:
        result = subprocess.run(  # noqa: S603 — фіксований набір аргументів
            ["ufw", *args],  # noqa: S607
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError as error:
        raise SetupError("ufw не встановлено (потрібен пакет ufw)") from error
    except subprocess.CalledProcessError as error:
        raise SetupError(
            f"ufw {' '.join(args)}: {error.stderr.strip() or error.stdout.strip()}"
        ) from error
    return result.stdout


class UfwFirewall:
    def __init__(self, run: Callable[[list[str]], str] = run_ufw) -> None:
        self._run = run

    def has_rule(self, rule: FirewallRule) -> bool:
        """Рядок `ufw status`: `<порт>/<tcp|udp>  ALLOW  <звідки>` (v6-рядки мають «(v6)» і інше джерело)."""
        for line in self._run(["status"]).splitlines():
            fields = line.split()
            if (
                len(fields) >= 3  # noqa: PLR2004 — до, дія, звідки
                and fields[0] == f"{rule.port}/{rule.proto}"
                and fields[1] == "ALLOW"
                and fields[-1] == rule.source
            ):
                return True
        return False

    def allow(self, rule: FirewallRule) -> None:
        self._run(
            [
                "allow",
                "from",
                rule.source,
                "to",
                "any",
                "port",
                str(rule.port),
                "proto",
                rule.proto,
            ]
        )

    def delete(self, rule: FirewallRule) -> None:
        # `--force`: без нього ufw питає підтвердження в живому терміналі.
        self._run(
            [
                "--force",
                "delete",
                "allow",
                "from",
                rule.source,
                "to",
                "any",
                "port",
                str(rule.port),
                "proto",
                rule.proto,
            ]
        )
