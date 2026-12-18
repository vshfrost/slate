"""Файл налаштувань `/etc/slate/slate.env` (права 0600)."""

from collections.abc import Mapping
from pathlib import Path


class EnvFile:
    def __init__(self, path: Path) -> None:
        raise NotImplementedError

    def read(self) -> Mapping[str, str]:
        raise NotImplementedError

    def update(self, values: Mapping[str, str]) -> None:
        raise NotImplementedError
