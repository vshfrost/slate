"""Host для справжнього Linux-сервера: потрібні root і systemd."""

import contextlib
import grp
import io
import os
import pwd
import re
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path

from application.ports.host import ArchiveKind, HostError, ListeningProcess

_USERADD = "/usr/sbin/useradd"
_USERMOD = "/usr/sbin/usermod"
_NOLOGIN = "/usr/sbin/nologin"
_SYSTEMCTL = "systemctl"


_APT = "apt-get"
_SS = "ss"
_DPKG_QUERY = "dpkg-query"
_LISTENER = re.compile(r'users:\(\("(?P<name>[^"]+)",pid=(?P<pid>\d+)')
_FETCH_TIMEOUT = 300


def _run(*command: str) -> None:
    run(command)


def run(command: Sequence[str], *, stdin: str | None = None) -> str:
    """Вивід команди. Збій — `HostError` лише з назвою команди й кодом: вивід і stdin можуть містити паролі."""
    try:
        result = subprocess.run(  # noqa: S603 — команди складені в коді, без введення користувача
            list(command),
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"},
        )
    except OSError as error:
        raise HostError(f"не вдалося запустити {Path(command[0]).name}") from error
    if result.returncode != 0:
        raise HostError(
            f"{Path(command[0]).name} завершилась із кодом {result.returncode}"
        )
    return result.stdout


class LinuxHost:
    def __init__(self) -> None:
        self._apt_updated = False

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
            *(("--home-dir", home, "--create-home") if home else ("--no-create-home",)),
            "--shell",
            _NOLOGIN,
            name,
        )

    def user_in_group(self, user: str, group: str) -> bool:
        try:
            return user in grp.getgrnam(group).gr_mem
        except KeyError:
            return False

    def add_user_to_group(self, user: str, group: str) -> None:
        # `-aG` дописує групу до наявних; без `-a` usermod замінив би всі.
        _run(_USERMOD, "-aG", group, user)

    def read_file(self, path: str) -> str | None:
        try:
            return Path(path).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def write_file(self, path: str, content: str, *, mode: int) -> None:
        """Замінює файл атомарно: сервіс не побачить напівзаписаного юніта."""
        self._write_atomically(path, content.encode("utf-8"), mode)

    def _write_atomically(self, path: str, data: bytes, mode: int) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(dir=target.parent, prefix=".slate-")
        try:
            with os.fdopen(descriptor, "wb") as file:
                file.write(data)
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
        _run(_SYSTEMCTL, "start", *names)

    def restart_units(self, names: Sequence[str]) -> None:
        _run(_SYSTEMCTL, "restart", *names)

    def file_exists(self, path: str) -> bool:
        return Path(path).exists()

    def package_installed(self, name: str) -> bool:
        try:
            status = run((_DPKG_QUERY, "-W", "-f=${Status}", name))
        except HostError:
            return False
        return status == "install ok installed"

    def install_packages(self, names: Sequence[str]) -> None:
        if not self._apt_updated:
            run((_APT, "update", "-qq"))
            self._apt_updated = True
        run((_APT, "install", "-y", "-qq", *names))

    def run(self, command: Sequence[str], *, stdin: str | None = None) -> str:
        return run(command, stdin=stdin)

    def fetch(self, url: str) -> bytes:
        request = urllib.request.Request(url, headers={"User-Agent": "slate-install"})  # noqa: S310 — адреси закріплені в коді
        try:
            with urllib.request.urlopen(request, timeout=_FETCH_TIMEOUT) as response:  # noqa: S310
                data: bytes = response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise HostError(f"не вдалося завантажити {url} ({error})") from error
        return data

    def unpack(self, data: bytes, dest: str, *, archive: ArchiveKind) -> None:
        if archive == "file":
            self._write_atomically(dest, data, 0o755)
            return
        Path(dest).mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            # filter="data": без абсолютних шляхів, виходу з теки, setuid і пристроїв.
            tar.extractall(dest, filter="data")

    def port_owner(self, port: int) -> ListeningProcess | None:
        output = run((_SS, "-ltnpH", f"sport = :{port}"))
        lines = [line for line in output.splitlines() if line.strip()]
        if not lines:
            return None
        found = _LISTENER.search(lines[0])
        if found is None:
            return ListeningProcess("невідомий процес", 0)
        return ListeningProcess(found["name"], int(found["pid"]))
