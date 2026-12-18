"""Теки версій: `/opt/slate/releases/<версія>` і посилання `current`."""

from pathlib import Path


class LocalReleases:
    def __init__(self, root: Path) -> None:
        self._root = root

    def active(self) -> str | None:
        return None

    def installed(self) -> list[str]:
        return []

    def checksum(self, path: str) -> str:
        return ""

    def install(self, version: str, archive: str) -> None:
        return None

    def activate(self, version: str) -> None:
        return None

    def remove(self, version: str) -> None:
        return None
