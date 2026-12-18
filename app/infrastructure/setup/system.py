"""Відомості про систему: часова зона й вільне місце."""

from pathlib import Path


class LocalSystem:
    def __init__(
        self,
        timezone_file: Path = Path("/etc/timezone"),
        localtime: Path = Path("/etc/localtime"),
    ) -> None:
        self._timezone_file = timezone_file
        self._localtime = localtime

    def timezone(self) -> str | None:
        raise NotImplementedError

    def free_gb(self, path: str) -> float:
        raise NotImplementedError
