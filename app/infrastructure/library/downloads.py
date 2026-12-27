"""Тека скачувань на диску, як її бачить worker."""

import asyncio
import logging
import shutil
from pathlib import Path, PurePosixPath

from application.download.add import MOVIES_FOLDER, SHOWS_FOLDER
from application.ports.library import LibraryUnavailable
from infrastructure.library.marker import keep_scanned

logger = logging.getLogger(__name__)

_NOT_REMOVED = "не вдалося прибрати файли скачування"
_MIN_DEPTH = 2  # `movies/<файл чи тека торента>`


class FilesystemDownloadsFolder:
    """`root` — тека скачувань для worker; `save_path` — та сама тека очима qBittorrent."""

    def __init__(self, root: str, save_path: str = "") -> None:
        self._root = Path(root)
        self._save_path = save_path

    async def keep_scanned(self) -> None:
        await asyncio.to_thread(self._keep_scanned)

    def _keep_scanned(self) -> None:
        for name in (MOVIES_FOLDER, SHOWS_FOLDER):
            keep_scanned(self._root / name)

    async def remove_files(self, content_path: str) -> None:
        await asyncio.to_thread(self._remove_files, content_path)

    def _remove_files(self, content_path: str) -> None:
        target = self._inside(content_path)
        try:
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            elif target.exists() or target.is_symlink():
                target.unlink()
        except OSError as error:
            logger.warning("Файли скачування не прибрано: %s", type(error).__name__)
            raise LibraryUnavailable(_NOT_REMOVED) from None

    def _inside(self, content_path: str) -> Path:
        """Шлях у теці worker: лише глибше за `movies/` чи `shows/`, інакше відмова."""
        try:
            relative = PurePosixPath(content_path).relative_to(self._save_path)
            root = self._root.resolve()
            target = (root / relative).resolve()
            first = target.relative_to(root).parts
        except ValueError:
            raise LibraryUnavailable(_NOT_REMOVED) from None
        if len(first) < _MIN_DEPTH or first[0] not in (MOVIES_FOLDER, SHOWS_FOLDER):
            raise LibraryUnavailable(_NOT_REMOVED)
        return target
