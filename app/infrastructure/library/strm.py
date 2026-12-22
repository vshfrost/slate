"""Тека `.strm` на диску — окрема бібліотека Jellyfin."""

import asyncio
import contextlib
import logging
from collections.abc import Sequence
from pathlib import Path

from application.ports.library import LibraryUnavailable
from domain.releases.library import links_to
from infrastructure.library.marker import keep_scanned

logger = logging.getLogger(__name__)

_FAILED = "не вдалося записати .strm у теку бібліотеки"
_NOT_REMOVED = "не вдалося прибрати .strm з теки бібліотеки"


class FilesystemStrmLibrary:
    def __init__(self, root: str) -> None:
        self._root = Path(root)
        # По одному: задачі йдуть одночасно, а теки в них спільні.
        self._turn = asyncio.Lock()

    async def write(self, files: Sequence[tuple[tuple[str, ...], str]]) -> None:
        async with self._turn:
            await asyncio.to_thread(self._write, files)

    async def remove(self, info_hash: str) -> int:
        async with self._turn:
            return await asyncio.to_thread(self._remove, info_hash)

    def _remove(self, info_hash: str) -> int:
        # Без примонтованої теки `.strm` лишилися б, а Jellyfin показував би мертвий запис.
        if not self._root.is_dir():
            logger.warning("Теки .strm нема")
            raise LibraryUnavailable(_NOT_REMOVED)
        removed = 0
        try:
            for path in list(self._root.rglob("*.strm")):
                if path.is_file() and links_to(
                    path.read_text(errors="ignore"), info_hash
                ):
                    keep_scanned(self._root / path.relative_to(self._root).parts[0])
                    path.unlink()
                    removed += 1
                    self._prune(path.parent)
        except OSError as error:
            logger.warning("Прибирання .strm не вдалося: %s", type(error).__name__)
            raise LibraryUnavailable(_NOT_REMOVED) from None
        return removed

    def _prune(self, folder: Path) -> None:
        """Прибирає спорожнілі теки твору й сезону; `movies/` і `shows/` лишаються."""
        while len(folder.relative_to(self._root).parts) > 1:
            try:
                folder.rmdir()
            except OSError:  # у теці ще щось є
                return
            folder = folder.parent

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
