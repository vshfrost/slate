"""Збирання `slate doctor`: справжні адаптери; тести підміняють HTTP, systemctl і root."""

from collections.abc import Callable
from typing import Any

from application.doctor.run import Probes
from application.ports.doctor import Database
from application.ports.setup import Network


def build_probes(  # noqa: PLR0913 — підміни для тестів
    env_file: str,
    *,
    urlopen: Callable[..., Any] | None = None,
    systemctl: Callable[[list[str]], str] | None = None,
    geteuid: Callable[[], int] | None = None,
    network: Network | None = None,
    database: Database | None = None,
) -> Probes:
    raise NotImplementedError
