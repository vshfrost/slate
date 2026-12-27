"""Тека скачувань на диску, як її бачить worker."""

import asyncio
from pathlib import Path

from application.download.add import MOVIES_FOLDER, SHOWS_FOLDER
from infrastructure.library.marker import keep_scanned


class FilesystemDownloadsFolder:
    def __init__(self, root: str, save_path: str = "") -> None:
        self._root = Path(root)
        self._save_path = save_path

    async def keep_scanned(self) -> None:
        await asyncio.to_thread(self._keep_scanned)

    def _keep_scanned(self) -> None:
        for name in (MOVIES_FOLDER, SHOWS_FOLDER):
            keep_scanned(self._root / name)

    async def remove_files(self, content_path: str) -> None:
        raise NotImplementedError
