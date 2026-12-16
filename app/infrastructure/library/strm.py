"""Тека `.strm` на диску — окрема бібліотека Jellyfin."""

import asyncio
import contextlib
import logging
from collections.abc import Sequence
from pathlib import Path

from application.ports.library import LibraryUnavailable

logger = logging.getLogger(__name__)

_FAILED = "не вдалося записати .strm у теку бібліотеки"


class FilesystemStrmLibrary:
    def __init__(self, root: str) -> None:
        self._root = Path(root)

    async def write(self, files: Sequence[tuple[tuple[str, ...], str]]) -> None:
        await asyncio.to_thread(self._write, files)

    async def remove(self, info_hash: str) -> int:
        return 0  # заглушка

    def _write(self, files: Sequence[tuple[tuple[str, ...], str]]) -> None:
        # Кореня не створюємо: без примонтованої теки файли лягли б повз Jellyfin.
        if not self._root.is_dir():
            logger.warning("Теки .strm нема")
            raise LibraryUnavailable(_FAILED)
        previous: list[tuple[Path, bytes | None]] = []
        created: list[Path] = []
        try:
            for segments, content in files:
                if any(s in ("", ".", "..") or "/" in s for s in segments):
                    raise LibraryUnavailable(_FAILED)
                target = self._root.joinpath(*segments)
                folder = self._root
                for segment in segments[:-1]:
                    folder /= segment
                    if not folder.is_dir():
                        folder.mkdir()
                        created.append(folder)
                previous.append(
                    (target, target.read_bytes() if target.is_file() else None)
                )
                _replace(target, content.encode())
        except OSError as error:
            logger.warning("Запис .strm не вдався: %s", type(error).__name__)
            _restore(previous, created)
            raise LibraryUnavailable(_FAILED) from None


def _replace(target: Path, content: bytes) -> None:
    """Jellyfin ніколи не бачить недописаного файлу."""
    temporary = target.with_name(f".{target.name[:40]}.tmp")
    try:
        temporary.write_bytes(content)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def _restore(previous: list[tuple[Path, bytes | None]], created: list[Path]) -> None:
    for target, content in reversed(previous):
        with contextlib.suppress(OSError):
            if content is None:
                target.unlink(missing_ok=True)
            else:
                _replace(target, content)
    for folder in reversed(created):
        with contextlib.suppress(OSError):
            folder.rmdir()
