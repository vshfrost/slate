"""Служби slate і сусідніх апок з systemd: стан, перезапуски, процесор і пам'ять із cgroup."""

from collections.abc import Callable, Sequence
from pathlib import Path

from application.ports.metrics import AppReading


class SystemdApps:
    def __init__(
        self,
        systemctl: Callable[[Sequence[str]], str],
        booted_marker: Path,
        cgroup_root: Path,
    ) -> None:
        self._systemctl = systemctl
        self._booted_marker = booted_marker
        self._cgroup_root = cgroup_root

    def read(self) -> tuple[AppReading, ...] | None:
        raise NotImplementedError
