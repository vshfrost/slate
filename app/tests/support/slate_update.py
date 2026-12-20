"""Фейки для `slate update`: канал релізів і сервіси; архів збирається по-справжньому."""

import gzip
import hashlib
import io
import tarfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from application.ports.updates import (
    Download,
    MigrationFailed,
    ReleaseNotFound,
    ReleaseStore,
    RestartFailed,
)

# Заглушка install.sh з архіву: те саме, що справжній, але без root і мережі.
INSTALL_SH = """#!/bin/sh
set -eu
root=${SLATE_ROOT:-/opt/slate}
version=$(cat "$(dirname "$0")/VERSION")
mkdir -p "$root/releases/$version"
touch "$root/releases/$version/.installed"
[ "${1:-}" = "--no-switch" ] || ln -sfn "releases/$version" "$root/current"
"""


def make_archive(version: str) -> bytes:
    """tar.gz зі структурою релізу: `slate-server-<версія>-linux-amd64/{VERSION,install.sh}`."""
    top = f"slate-server-{version}-linux-amd64"
    buffer = io.BytesIO()
    # mtime=0: gzip не пише поточний час у заголовок, архів однієї версії завжди той самий.
    with (
        gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as gz,
        tarfile.open(fileobj=gz, mode="w") as archive,
    ):
        for name, content, mode in (
            ("VERSION", f"{version}\n".encode(), 0o644),
            ("install.sh", INSTALL_SH.encode(), 0o755),
        ):
            info = tarfile.TarInfo(f"{top}/{name}")
            info.size = len(content)
            info.mode = mode
            archive.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


class FakeFeed:
    def __init__(self, workdir: Path) -> None:
        self._workdir = workdir
        self.latest_version = ""
        self.releases: dict[str, tuple[bytes, str]] = {}
        self.downloaded: list[str] = []

    def publish(
        self,
        version: str,
        *,
        sha256: str | None = None,
        archive: bytes | None = None,
    ) -> None:
        archive = archive if archive is not None else make_archive(version)
        self.releases[version] = (
            archive,
            sha256 or hashlib.sha256(archive).hexdigest(),
        )

    def latest(self) -> str:
        return self.latest_version

    @contextmanager
    def download(self, version: str) -> Iterator[Download]:
        if version not in self.releases:
            raise ReleaseNotFound(version)
        self.downloaded.append(version)
        archive, sha256 = self.releases[version]
        path = self._workdir / f"{version}.tar.gz"
        path.write_bytes(archive)
        try:
            yield Download(str(path), sha256)
        finally:
            path.unlink()


class FakeServices:
    def __init__(self, store: ReleaseStore) -> None:
        self._store = store
        self.fail_migration = False
        # Версія, на якій перезапуск падає (на інших проходить).
        self.fail_restart_on: str | None = None
        # Порядок викликів і версія, активна в ту мить: `migrate:0.3.0`, `restart:0.3.0`.
        self.calls: list[str] = []

    def migrate(self) -> None:
        self.calls.append(f"migrate:{self._store.active()}")
        if self.fail_migration:
            raise MigrationFailed

    def restart(self) -> None:
        active = self._store.active()
        self.calls.append(f"restart:{active}")
        if active == self.fail_restart_on:
            raise RestartFailed
