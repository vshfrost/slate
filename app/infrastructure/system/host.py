"""Host для справжнього Linux-сервера: потрібні root і systemd."""

import contextlib
import os
import pwd
import subprocess
import tempfile
from collections.abc import Sequence
from pathlib import Path

from application.ports.host import ArchiveKind, ListeningProcess

_USERADD = "/usr/sbin/useradd"
_NOLOGIN = "/usr/sbin/nologin"
_SYSTEMCTL = "systemctl"


def _run(*command: str) -> None:
    subprocess.run(command, check=True)  # noqa: S603 — команди складені тут, без введення користувача


class LinuxHost:
    def user_exists(self, name: str) -> bool:
        try:
            pwd.getpwnam(name)
        except KeyError:
            return False
        return True

    def create_system_user(self, name: str, *, home: str | None = None) -> None:
        _run(
            _USERADD,
            "--system",
            "--user-group",
            "--no-create-home",
            "--shell",
            _NOLOGIN,
            name,
        )

    def read_file(self, path: str) -> str | None:
        try:
            return Path(path).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def write_file(self, path: str, content: str, *, mode: int) -> None:
        """Замінює файл атомарно: сервіс не побачить напівзаписаного юніта."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(dir=target.parent, prefix=".slate-")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as file:
                file.write(content)
            Path(temporary).chmod(mode)
            Path(temporary).replace(target)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                Path(temporary).unlink()
            raise

    def create_file_if_missing(self, path: str, content: str, *, mode: int) -> bool:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            # O_EXCL і права при створенні: файл з токенами не буває доступним іншим.
            descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
        except FileExistsError:
            return False
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(content)
        return True

    def reload_units(self) -> None:
        _run(_SYSTEMCTL, "daemon-reload")

    def enable_units(self, names: Sequence[str]) -> None:
        _run(_SYSTEMCTL, "enable", *names)

    def disable_units(self, names: Sequence[str]) -> None:
        _run(_SYSTEMCTL, "disable", *names)

    def start_units(self, names: Sequence[str]) -> None:
        raise NotImplementedError

    def file_exists(self, path: str) -> bool:
        raise NotImplementedError

    def package_installed(self, name: str) -> bool:
        raise NotImplementedError

    def install_packages(self, names: Sequence[str]) -> None:
        raise NotImplementedError

    def run(self, command: Sequence[str], *, stdin: str | None = None) -> str:
        raise NotImplementedError

    def fetch(self, url: str) -> bytes:
        raise NotImplementedError

    def unpack(self, data: bytes, dest: str, *, archive: ArchiveKind) -> None:
        raise NotImplementedError

    def port_owner(self, port: int) -> ListeningProcess | None:
        raise NotImplementedError
