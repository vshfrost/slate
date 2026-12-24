"""Ресурси сервера: ядра й оперативна пам'ять."""

import os
from collections.abc import Callable
from pathlib import Path

from application.ports.metrics import ServerReading

_KIB = 1024


class ProcServer:
    def __init__(
        self,
        meminfo: Path = Path("/proc/meminfo"),
        cpu_count: Callable[[], int | None] = os.cpu_count,
    ) -> None:
        self._meminfo = meminfo
        self._cpu_count = cpu_count

    def read(self) -> ServerReading:
        sizes = {}
        for line in self._meminfo.read_text().splitlines():
            name, _, rest = line.partition(":")
            sizes[name] = int(rest.split()[0]) * _KIB
        return ServerReading(
            cpu_cores=self._cpu_count() or 1,
            memory_total_bytes=sizes["MemTotal"],
            memory_available_bytes=sizes["MemAvailable"],
        )
