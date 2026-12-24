"""Місце на диску теки скачувань."""

from application.ports.metrics import DiskUsage


class DownloadsDisk:
    def __init__(self, *, path: str) -> None:
        self._path = path

    def usage(self) -> DiskUsage | None:
        raise NotImplementedError
