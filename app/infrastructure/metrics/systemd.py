"""Служби slate і сусідніх апок з systemd: стан, перезапуски, процесор і пам'ять із cgroup."""

import re
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from application.metrics.apps import POSTGRES, UNITS
from application.ports.metrics import AppReading, AppsUnavailable

_PROPERTIES = (
    "--property=Id,LoadState,ActiveState,UnitFileState,ControlGroup,NRestarts,"
    "IOReadBytes,IOWriteBytes,IPIngressBytes,IPEgressBytes"
)
# Служба вимкнена чи замаскована — про неї рядків нема, як і про ту, що не встановлена.
_OFF = frozenset({"disabled", "masked", "masked-runtime"})
_POSTGRES_UNIT = re.compile(r"postgresql@[\w.]+-main\.service")
_MICRO = 1_000_000
_NOT_AVAILABLE = 2**64 - 1


def run_systemctl(arguments: Sequence[str]) -> str:
    return subprocess.run(  # noqa: S603 — команда складена тут
        ["systemctl", *arguments],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    ).stdout


class SystemdApps:
    def __init__(
        self,
        systemctl: Callable[[Sequence[str]], str] = run_systemctl,
        booted_marker: Path = Path("/run/systemd/system"),
        cgroup_root: Path = Path("/sys/fs/cgroup"),
    ) -> None:
        self._systemctl = systemctl
        self._booted_marker = booted_marker
        self._cgroup_root = cgroup_root

    def read(self) -> tuple[AppReading, ...] | None:
        if not self._booted_marker.is_dir():
            return None
        try:
            postgres = self._postgres_units()
            shown = self._show([*UNITS.values(), *postgres])
        except (OSError, subprocess.SubprocessError) as error:
            raise AppsUnavailable(f"systemctl не відповів: {error}") from error
        wanted = dict(UNITS)
        if (chosen := _choose(postgres, shown)) is not None:
            wanted[POSTGRES] = chosen
        readings = []
        for app, unit in wanted.items():
            properties = shown.get(unit, {})
            if (
                properties.get("LoadState") != "loaded"
                or properties.get("UnitFileState") in _OFF
            ):
                continue
            readings.append(self._reading(app, properties))
        return tuple(readings)

    def _postgres_units(self) -> list[str]:
        listing = self._systemctl(
            [
                "list-units",
                "--all",
                "--plain",
                "--no-legend",
                "--no-pager",
                "postgresql@*",
            ]
        )
        found = (
            line.split(maxsplit=1)[0] for line in listing.splitlines() if line.strip()
        )
        return sorted(name for name in found if _POSTGRES_UNIT.fullmatch(name))

    def _show(self, units: Sequence[str]) -> dict[str, dict[str, str]]:
        output = self._systemctl(["show", *units, _PROPERTIES])
        shown = {}
        for block in output.split("\n\n"):
            properties = dict(
                line.partition("=")[::2] for line in block.splitlines() if "=" in line
            )
            if "Id" in properties:
                shown[properties["Id"]] = properties
        return shown

    def _reading(self, app: str, properties: dict[str, str]) -> AppReading:
        group = properties.get("ControlGroup", "")
        cpu = memory = {}
        if group:
            directory = self._cgroup_root / group.lstrip("/")
            cpu = _read_stat(directory / "cpu.stat")
            memory = _read_stat(directory / "memory.stat")
        usage = cpu.get("usage_usec")
        return AppReading(
            app=app,
            up=properties.get("ActiveState") == "active",
            # Лічильник cgroup — уся служба разом із дочірніми процесами.
            cpu_seconds=None if usage is None else usage / _MICRO,
            anon_bytes=memory.get("anon"),
            file_bytes=memory.get("file"),
            crashes=_count(properties.get("NRestarts", "")),
            disk_read_bytes=_counter(properties.get("IOReadBytes", "")),
            disk_written_bytes=_counter(properties.get("IOWriteBytes", "")),
            network_receive_bytes=_counter(properties.get("IPIngressBytes", "")),
            network_transmit_bytes=_counter(properties.get("IPEgressBytes", "")),
        )


def _choose(candidates: Sequence[str], shown: dict[str, dict[str, str]]) -> str | None:
    """Кілька версій Postgres — працююча; жодної — остання за назвою."""
    for unit in candidates:
        if shown.get(unit, {}).get("ActiveState") == "active":
            return unit
    return candidates[-1] if candidates else None


def _read_stat(path: Path) -> dict[str, int]:
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return {}  # контролер cgroup не ввімкнено або служба щойно зупинилась
    stat = {}
    for line in lines:
        name, _, value = line.partition(" ")
        if value.strip().isdigit():
            stat[name] = int(value)
    return stat


def _count(value: str) -> int:
    return int(value) if value.isdigit() else 0


def _counter(value: str) -> int | None:
    """Лічильник обліку; облік вимкнено — systemd віддає `[not set]` чи максимум uint64."""
    number = int(value) if value.isdigit() else None
    return None if number == _NOT_AVAILABLE else number
