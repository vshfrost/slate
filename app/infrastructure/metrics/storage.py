"""Місце на диску теки скачувань."""

import shutil

from application.ports.metrics import DiskUsage


class DownloadsDisk:
    def __init__(self, *, path: str) -> None:
        self._path = path

    def usage(self) -> DiskUsage | None:
        try:
            usage = shutil.disk_usage(self._path)
        except OSError:
            return None  # теки нема чи її не прочитати
        return DiskUsage(size_bytes=usage.total, free_bytes=usage.free)
