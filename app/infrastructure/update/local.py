"""Теки версій: `/opt/slate/releases/<версія>` і посилання `current`."""

import hashlib
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from application.ports.updates import InstallFailed
from application.update.versions import version_key

INSTALLED_MARK = ".installed"


class LocalReleases:
    def __init__(self, root: Path) -> None:
        self._root = root

    @property
    def _releases(self) -> Path:
        return self._root / "releases"

    @property
    def _current(self) -> Path:
        return self._root / "current"

    def active(self) -> str | None:
        try:
            return self._current.readlink().name
        except FileNotFoundError, OSError:
            return None

    def installed(self) -> list[str]:
        if not self._releases.is_dir():
            return []
        names = (path.name for path in self._releases.iterdir() if path.is_dir())
        return sorted(names, key=version_key)

    def checksum(self, path: str) -> str:
        digest = hashlib.sha256()
        with Path(path).open("rb") as file:
            while chunk := file.read(1 << 20):
                digest.update(chunk)
        return digest.hexdigest()

    def install(self, version: str, archive: str) -> None:
        """Розпаковує архів і запускає його `install.sh --no-switch`: версія лягає поруч, `current` не міняється."""
        self._root.mkdir(parents=True, exist_ok=True)
        target = self._releases / version
        try:
            with tempfile.TemporaryDirectory(dir=self._root, prefix=".unpack-") as tmp:
                with tarfile.open(archive) as tar:
                    tar.extractall(tmp, filter="data")
                (script,) = Path(tmp).glob("*/install.sh")
                subprocess.run(  # noqa: S603 — скрипт з архіву, суму якого щойно перевірено
                    [str(script), "--no-switch"],
                    check=True,
                    env={**os.environ, "SLATE_ROOT": str(self._root)},
                )
            if not (target / INSTALLED_MARK).exists():
                raise FileNotFoundError(INSTALLED_MARK)
        except (
            OSError,
            ValueError,
            tarfile.TarError,
            subprocess.CalledProcessError,
        ) as error:
            shutil.rmtree(target, ignore_errors=True)
            raise InstallFailed(version) from error

    def activate(self, version: str) -> None:
        """Нове посилання поруч, потім `rename` поверх `current`: посилання ніколи не зникає."""
        temporary = self._root / ".current.new"
        temporary.unlink(missing_ok=True)
        temporary.symlink_to(f"releases/{version}")
        temporary.replace(self._current)

    def remove(self, version: str) -> None:
        shutil.rmtree(self._releases / version, ignore_errors=True)
