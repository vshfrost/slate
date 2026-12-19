"""Відомості про систему: часова зона й вільне місце."""

import shutil
from pathlib import Path

_ZONEINFO = "zoneinfo"
_GIB = 1024**3


class LocalSystem:
    def __init__(
        self,
        timezone_file: Path = Path("/etc/timezone"),
        localtime: Path = Path("/etc/localtime"),
    ) -> None:
        self._timezone_file = timezone_file
        self._localtime = localtime

    def timezone(self) -> str | None:
        """`/etc/timezone` (Debian) або посилання `/etc/localtime` → `…/zoneinfo/<зона>`."""
        try:
            name = self._timezone_file.read_text().strip()
        except OSError:
            name = ""
        if name:
            return name
        try:
            target = self._localtime.readlink()
        except OSError:
            return None
        parts = target.parts
        if _ZONEINFO not in parts:
            return None
        zone = "/".join(parts[parts.index(_ZONEINFO) + 1 :])
        return zone or None

    def free_gb(self, path: str) -> float:
        """Теки може ще не бути: беремо найближчу наявну батьківську."""
        folder = Path(path)
        while not folder.exists() and folder != folder.parent:
            folder = folder.parent
        return shutil.disk_usage(folder).free / _GIB
