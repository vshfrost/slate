"""qBittorrent: профіль на диску й systemd, веб-API для перевірки входу."""

import http.client
import json
import secrets
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from application.install.service_units import QBITTORRENT
from application.ports.setup import ServiceUnavailable
from application.setup.wizard import SetupError

_CONF_MODE = 0o600
_SALT_BYTES = 16
_TIMEOUT = 5.0
_BODY_LIMIT = 20 * 1024 * 1024


def run_systemctl(args: list[str]) -> str:
    try:
        result = subprocess.run(  # noqa: S603 — фіксований набір аргументів
            ["systemctl", *args],  # noqa: S607
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError as error:
        raise SetupError("systemctl не знайдено: потрібен systemd") from error
    # `is-active` вертає ненульовий код для зупиненого юніта, а текст стану — у stdout.
    if result.returncode != 0 and args[0] != "is-active":
        raise SetupError(
            f"systemctl {' '.join(args)}: {result.stderr.strip() or result.stdout.strip()}"
        )
    return result.stdout


class LocalQBittorrentProfile:
    def __init__(
        self,
        conf_path: str = "/var/lib/qbittorrent/qBittorrent/config/qBittorrent.conf",
        *,
        systemctl: Callable[[list[str]], str] = run_systemctl,
        owner: str | None = "qbittorrent",
    ) -> None:
        self._conf = Path(conf_path)
        self._systemctl = systemctl
        self._owner = owner

    def read_conf(self) -> str | None:
        try:
            return self._conf.read_text()
        except FileNotFoundError:
            return None
        except PermissionError as error:
            raise SetupError(
                f"Немає прав читати {self._conf}: запусти slate setup від root"
            ) from error

    def new_salt(self) -> bytes:
        return secrets.token_bytes(_SALT_BYTES)

    def is_running(self) -> bool:
        return self._systemctl(["is-active", QBITTORRENT]).strip() == "active"

    def stop(self) -> None:
        self._systemctl(["stop", QBITTORRENT])

    def write_conf(self, text: str) -> None:
        try:
            missing: list[Path] = []
            folder = self._conf.parent
            while not folder.exists():
                missing.append(folder)
                folder = folder.parent
            for created in reversed(missing):
                created.mkdir()
                self._give(created)
            temp = self._conf.with_name(f".{self._conf.name}.tmp")
            temp.write_text(text)
            temp.chmod(_CONF_MODE)
            self._give(temp)
            temp.replace(self._conf)
        except PermissionError as error:
            raise SetupError(
                f"Немає прав на {self._conf}: запусти slate setup від root ({error})"
            ) from error

    def _give(self, path: Path) -> None:
        if self._owner is None:
            return
        try:
            shutil.chown(path, user=self._owner, group=self._owner)
        except LookupError as error:
            raise SetupError(
                f"Немає користувача «{self._owner}» ({error}). Спершу: slate install"
            ) from error

    def start(self) -> None:
        self._systemctl(["start", QBITTORRENT])


class QBittorrentWebApi:
    def __init__(
        self,
        *,
        urlopen: Callable[..., Any] = urllib.request.urlopen,
        attempts: int = 10,
        pause: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._urlopen = urlopen
        self._attempts = attempts
        self._pause = pause
        self._sleep = sleep

    def torrents(self, url: str, user: str, password: str) -> int:
        """Вхід і список торентів, як у slate. Лише помилки з'єднання повторюються: сервіс щойно стартував."""
        base = url.rstrip("/")
        for attempt in range(self._attempts):
            try:
                return self._once(base, user, password)
            except OSError, http.client.HTTPException:
                if attempt + 1 < self._attempts:
                    self._sleep(self._pause)
        raise ServiceUnavailable(
            f"qBittorrent не відповідає за адресою {base}. "
            "Перевір: systemctl status qbittorrent-nox"
        )

    def _once(self, base: str, user: str, password: str) -> int:
        form = urllib.parse.urlencode({"username": user, "password": password})
        login = urllib.request.Request(  # noqa: S310 — адреса з налаштувань
            f"{base}/api/v2/auth/login",
            data=form.encode(),
            headers={"Referer": base},
        )
        try:
            with self._urlopen(login, timeout=_TIMEOUT) as response:
                cookie = str(response.headers.get("Set-Cookie", "")).partition(";")[0]
                accepted = response.read(_BODY_LIMIT).strip() == b"Ok."
            if not accepted or not cookie:
                raise ServiceUnavailable(
                    "qBittorrent не прийняв логін і пароль. Запусти крок знову: slate setup qbittorrent"
                )
            listing = urllib.request.Request(  # noqa: S310
                f"{base}/api/v2/torrents/info",
                headers={"Cookie": cookie, "Referer": base},
            )
            with self._urlopen(listing, timeout=_TIMEOUT) as response:
                found = json.loads(response.read(_BODY_LIMIT))
        except urllib.error.HTTPError as error:
            with error:
                code = error.code
            raise ServiceUnavailable(
                f"qBittorrent відповів HTTP {code}. Перевір логін, пароль і чи не заблоковано адресу"
            ) from None
        except ValueError:
            raise ServiceUnavailable(
                "qBittorrent відповів не списком торентів"
            ) from None
        if not isinstance(found, list):
            raise ServiceUnavailable("qBittorrent відповів не списком торентів")
        return len(found)
