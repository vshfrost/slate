"""Фейки для /metrics: systemctl з деревом cgroup у теці тесту й файл /proc/meminfo."""

import re
from collections.abc import Sequence
from pathlib import Path

_SHOWN = (
    "Id",
    "LoadState",
    "ActiveState",
    "UnitFileState",
    "ControlGroup",
    "NRestarts",
    "IOReadBytes",
    "IOWriteBytes",
    "IPIngressBytes",
    "IPEgressBytes",
)
# Так systemd відповідає, коли облік для служби не ввімкнено.
_NOT_SET = "[not set]"
_MB = 1024 * 1024


class FakeSystemd:
    """`systemctl show` / `list-units` і cgroup v2 служб. Без `boot()` systemd на сервері нема (контейнер)."""

    def __init__(self, root: Path) -> None:
        self.marker = root / "run" / "systemd" / "system"
        self.cgroups = root / "cgroup"
        self.broken = False
        self._units: dict[str, dict[str, str]] = {}

    def boot(self) -> None:
        self.marker.mkdir(parents=True, exist_ok=True)

    def add(
        self,
        unit: str,
        *,
        active: bool = True,
        enabled: bool = True,
        restarts: int = 0,
        cpu_seconds: float = 0.0,
        anon_mb: int = 0,
        file_mb: int = 0,
        accounting: bool = True,
        disk_read_mb: int = 0,
        disk_written_mb: int = 0,
        received_mb: int = 0,
        transmitted_mb: int = 0,
    ) -> None:
        counted = accounting and active
        group = f"/system.slice/{unit}" if active else ""
        self._units[unit] = {
            "Id": unit,
            "LoadState": "loaded",
            "ActiveState": "active" if active else "inactive",
            "UnitFileState": "enabled" if enabled else "disabled",
            "ControlGroup": group,
            "NRestarts": str(restarts),
            "IOReadBytes": str(disk_read_mb * _MB) if counted else _NOT_SET,
            "IOWriteBytes": str(disk_written_mb * _MB) if counted else _NOT_SET,
            "IPIngressBytes": str(received_mb * _MB) if counted else _NOT_SET,
            "IPEgressBytes": str(transmitted_mb * _MB) if counted else _NOT_SET,
        }
        if not active:
            return
        directory = self.cgroups / group.lstrip("/")
        directory.mkdir(parents=True, exist_ok=True)
        # Лічильник cgroup — уся служба разом із дочірніми процесами.
        (directory / "cpu.stat").write_text(
            f"usage_usec {round(cpu_seconds * 1_000_000)}\nuser_usec 1\nsystem_usec 1\n"
        )
        (directory / "memory.stat").write_text(
            f"anon {anon_mb * _MB}\nfile {file_mb * _MB}\nkernel_stack 4096\n"
        )

    def systemctl(self, arguments: Sequence[str]) -> str:
        if self.broken:
            raise OSError("systemctl: Failed to connect to bus")
        command, *rest = arguments
        if command == "list-units":
            return "".join(
                f"  {unit} loaded active running PostgreSQL Cluster\n"
                for unit in self._units
                if re.fullmatch(r"postgresql@[\w.]+-main\.service", unit)
            )
        assert command == "show", arguments
        blocks = []
        for unit in (item for item in rest if not item.startswith("-")):
            props = self._units.get(
                unit,
                {
                    "Id": unit,
                    "LoadState": "not-found",
                    "ActiveState": "inactive",
                    "UnitFileState": "",
                    "ControlGroup": "",
                    "NRestarts": "0",
                    **{key: _NOT_SET for key in _SHOWN[6:]},
                },
            )
            blocks.append("".join(f"{key}={props[key]}\n" for key in _SHOWN))
        return "\n".join(blocks)


def write_meminfo(path: Path, *, total_mb: int, available_mb: int) -> None:
    path.write_text(
        f"MemTotal:       {total_mb * 1024} kB\nMemFree:           1024 kB\n"
        f"MemAvailable:   {available_mb * 1024} kB\nBuffers:           1024 kB\n"
    )


def parse_exposition(body: str) -> dict[tuple[str, frozenset[tuple[str, str]]], float]:
    """Текст Prometheus → {(ім'я, мітки): значення}; коментарі пропускаються."""
    samples: dict[tuple[str, frozenset[tuple[str, str]]], float] = {}
    for line in body.splitlines():
        if not line or line.startswith("#"):
            continue
        found = re.fullmatch(r"(\w+)(?:\{(.*)\})? (\S+)", line)
        assert found, f"не рядок Prometheus: {line!r}"
        name, raw_labels, value = found.groups()
        labels = frozenset(re.findall(r'(\w+)="([^"]*)"', raw_labels or ""))
        samples[(name, labels)] = float(value)
    return samples
