"""Файл налаштувань `/etc/slate/slate.env` (права 0600)."""

import os
import re
from collections.abc import Mapping
from pathlib import Path

_MODE = 0o600
_NEEDS_QUOTES = re.compile(r"[\s#\"'\\$]")
_KEY = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=")


def _quote(value: str) -> str:
    if "\n" in value or "\r" in value:
        raise ValueError("Значення не може містити переведення рядка")
    if not value or not _NEEDS_QUOTES.search(value):
        return value
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _unquote(raw: str) -> str:
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':  # noqa: PLR2004 — пара лапок
        return re.sub(r"\\(.)", r"\1", raw[1:-1])
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":  # noqa: PLR2004 — пара лапок
        return raw[1:-1]
    return raw


class EnvFile:
    def __init__(self, path: Path) -> None:
        self._path = path

    def _lines(self) -> list[str]:
        if not self._path.exists():
            return []
        return self._path.read_text().splitlines()

    def read(self) -> Mapping[str, str]:
        values: dict[str, str] = {}
        for line in self._lines():
            found = _KEY.match(line)
            if found and not line.lstrip().startswith("#"):
                values[found.group(1)] = _unquote(line.partition("=")[2])
        return values

    def update(self, values: Mapping[str, str]) -> None:
        lines = self._lines()
        pending = dict(values)
        for index, line in enumerate(lines):
            found = _KEY.match(line)
            if found and found.group(1) in pending:
                lines[index] = f"{found.group(1)}={_quote(pending.pop(found.group(1)))}"
        lines += [f"{key}={_quote(value)}" for key, value in pending.items()]
        self._write("\n".join(lines) + "\n")

    def _write(self, text: str) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_name(f".{self._path.name}.tmp")
        # Права задаються при створенні: секрет ніколи не лежить у файлі ширших прав.
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, _MODE)
        try:
            with os.fdopen(fd, "w") as handle:
                handle.write(text)
            temp.chmod(_MODE)
            temp.replace(self._path)
        finally:
            temp.unlink(missing_ok=True)
