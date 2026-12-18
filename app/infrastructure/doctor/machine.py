"""Сервер для `slate doctor`: root, файл налаштувань, служби systemd, `.strm`."""

import os
from collections.abc import Callable, Mapping
from pathlib import Path

from infrastructure.setup.env_file import EnvFile

_LINE_LIMIT = 4096
STREAM_MARK = "/stream?link="


class LocalMachine:
    def __init__(
        self,
        env_path: Path,
        *,
        systemctl: Callable[[list[str]], str],
        geteuid: Callable[[], int] = os.geteuid,
    ) -> None:
        self._env_path = env_path
        self._systemctl = systemctl
        self._geteuid = geteuid

    def is_root(self) -> bool:
        return self._geteuid() == 0

    def settings(self) -> Mapping[str, str] | None:
        if not self._env_path.exists():
            return None
        return EnvFile(self._env_path).read()

    def unit_active(self, name: str) -> bool:
        return self._systemctl(["is-active", name]).strip() == "active"

    def strm_streams(self, folder: str) -> list[str]:
        root = Path(folder)
        if not root.is_dir():
            return []
        lines: list[str] = []
        for path in sorted(root.rglob("*.strm")):
            try:
                with path.open() as handle:
                    line = handle.readline(_LINE_LIMIT).strip()
            except OSError, UnicodeDecodeError:
                continue
            if STREAM_MARK in line:
                lines.append(line)
        return lines
