"""Ресурси сервера: ядра й оперативна пам'ять."""

from collections.abc import Callable
from pathlib import Path

from application.ports.metrics import ServerReading


class ProcServer:
    def __init__(self, meminfo: Path, cpu_count: Callable[[], int | None]) -> None:
        self._meminfo = meminfo
        self._cpu_count = cpu_count

    def read(self) -> ServerReading:
        raise NotImplementedError
