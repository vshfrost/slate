"""Тека `.strm` на диску — окрема бібліотека Jellyfin."""

import asyncio
import contextlib
import logging
import os
import shutil
from collections.abc import Sequence
from pathlib import Path

from application.ports.library import LibraryUnavailable
from domain.releases.library import linked_hash, links_to
from infrastructure.library.marker import keep_scanned

logger = logging.getLogger(__name__)

_FAILED = "не вдалося записати .strm у теку бібліотеки"
_NOT_REMOVED = "не вдалося прибрати .strm з теки бібліотеки"
_MIN_DEPTH = 2  # `movies|shows/…/<файл>.strm`


class FilesystemStrmLibrary:
    def __init__(self, root: str) -> None:
        self._root = Path(root)
        # По одному: задачі йдуть одночасно, а теки в них спільні.
        self._turn = asyncio.Lock()

    async def write(
        self,
        files: Sequence[tuple[tuple[str, ...], str]],
        *,
        replacing: Sequence[tuple[str, ...]] = (),
    ) -> dict[tuple[str, ...], str]:
        async with self._turn:
            return await asyncio.to_thread(self._write, files, replacing)

    async def in_use(self, info_hash: str) -> bool:
        async with self._turn:
            return await asyncio.to_thread(self._in_use, info_hash)

    def _in_use(self, info_hash: str) -> bool:
        if not self._root.is_dir():
            raise LibraryUnavailable(_NOT_REMOVED)
        try:
            return any(
                path.is_file() and links_to(path.read_text(errors="ignore"), info_hash)
                for path in self._root.rglob("*.strm")
            )
        except OSError:
            raise LibraryUnavailable(_NOT_REMOVED) from None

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

    async def entries(self, info_hash: str) -> list[tuple[str, ...]]:
        async with self._turn:
            return await asyncio.to_thread(self._entries, info_hash)

    def _entries(self, info_hash: str) -> list[tuple[str, ...]]:
        if not self._root.is_dir():
            raise LibraryUnavailable(_NOT_REMOVED)
        try:
            return sorted(
                path.relative_to(self._root).parts
                for path in self._root.rglob("*.strm")
                if path.is_file()
                and links_to(path.read_text(errors="ignore"), info_hash)
            )
        except OSError:
            raise LibraryUnavailable(_NOT_REMOVED) from None

    async def read(
        self, paths: Sequence[tuple[str, ...]]
    ) -> dict[tuple[str, ...], str]:
        async with self._turn:
            return await asyncio.to_thread(self._read, paths)

    def _read(self, paths: Sequence[tuple[str, ...]]) -> dict[tuple[str, ...], str]:
        try:
            return {
                segments: self._root.joinpath(*segments).read_text()
                for segments in paths
                if len(segments) >= _MIN_DEPTH
                and not any(s in ("", ".", "..") or "/" in s for s in segments)
            }
        except OSError:
            raise LibraryUnavailable(_NOT_REMOVED) from None

    async def remove_entries(self, paths: Sequence[tuple[str, ...]]) -> int:
        async with self._turn:
            return await asyncio.to_thread(self._remove_entries, paths)

    def _remove_entries(self, paths: Sequence[tuple[str, ...]]) -> int:
        if not self._root.is_dir():
            logger.warning("Теки .strm нема")
            raise LibraryUnavailable(_NOT_REMOVED)
        removed = 0
        try:
            for segments in paths:
                if len(segments) < _MIN_DEPTH or any(
                    s in ("", ".", "..") or "/" in s for s in segments
                ):
                    raise LibraryUnavailable(_NOT_REMOVED)
                path = self._root.joinpath(*segments)
                if path.suffix == ".strm" and path.is_file():
                    keep_scanned(self._root / segments[0])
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

    def _write(
        self,
        files: Sequence[tuple[tuple[str, ...], str]],
        replacing: Sequence[tuple[str, ...]],
    ) -> dict[tuple[str, ...], str]:
        # Кореня не створюємо: без примонтованої теки файли лягли б повз Jellyfin.
        if not self._root.is_dir():
            logger.warning("Теки .strm нема")
            raise LibraryUnavailable(_FAILED)
        for segments in (*(s for s, _ in files), *replacing):
            if not segments or any(s in ("", ".", "..") or "/" in s for s in segments):
                raise LibraryUnavailable(_FAILED)
        previous: list[tuple[Path, bytes | None]] = []
        created: list[Path] = []
        before: dict[tuple[str, ...], str] = {}
        try:
            before, stale = self._linked(replacing, keep={s for s, _ in files})
            for segments, content in files:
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
            self._hand_over([*created, *(path for path, _ in previous)])
            for path in stale:
                previous.append((path, path.read_bytes()))
                path.unlink()
        except OSError as error:
            logger.warning("Запис .strm не вдався: %s", type(error).__name__)
            _restore(previous, created)
            raise LibraryUnavailable(_FAILED) from None
        for path in stale:
            self._prune(path.parent)
        return before

    def _hand_over(self, paths: Sequence[Path]) -> None:
        """Пише root (`slate setup import`): нові теки й файли віддаються власникові теки бібліотеки,
        інакше worker не зможе їх міняти й прибирати."""
        if os.geteuid() != 0:
            return
        owner = self._root.stat()
        for path in paths:
            shutil.chown(path, user=owner.st_uid, group=owner.st_gid)

    async def linked(
        self, paths: Sequence[tuple[str, ...]]
    ) -> dict[tuple[str, ...], str]:
        async with self._turn:
            return await asyncio.to_thread(self._linked_paths, paths)

    def _linked_paths(
        self, paths: Sequence[tuple[str, ...]]
    ) -> dict[tuple[str, ...], str]:
        found = {}
        try:
            for segments in paths:
                target = self._root.joinpath(*segments)
                if target.is_file():
                    line = target.read_text(errors="ignore")
                    found[segments] = linked_hash(line) or ""
        except OSError:
            raise LibraryUnavailable(_FAILED) from None
        return found

    def _linked(
        self, folders: Sequence[tuple[str, ...]], keep: set[tuple[str, ...]]
    ) -> tuple[dict[tuple[str, ...], str], list[Path]]:
        """Що лежить у теках: шлях → hash, і `.strm`, яких нема серед `keep`."""
        found: dict[tuple[str, ...], str] = {}
        stale: list[Path] = []
        for folder in folders:
            directory = self._root.joinpath(*folder)
            if not directory.is_dir():
                continue
            for path in sorted(directory.glob("*.strm")):
                info_hash = linked_hash(path.read_text(errors="ignore"))
                if not path.is_file() or info_hash is None:
                    continue  # чужий файл не чіпаємо
                segments = (*folder, path.name)
                found[segments] = info_hash
                if segments not in keep:
                    stale.append(path)
        return found, stale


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
