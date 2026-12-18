"""Фейки qBittorrent для майстра `slate setup`: systemd, веб-API і профіль на диску (tmp_path)."""

import base64
import hashlib
import io
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from email.message import Message
from pathlib import Path
from typing import Any

_PBKDF2_ITERATIONS = 100_000
_DEFAULT_PORT = 8080


class _Response(io.BytesIO):
    def __init__(self, body: bytes, headers: dict[str, str] | None = None) -> None:
        super().__init__(body)
        self.headers = Message()
        for name, value in (headers or {}).items():
            self.headers[name] = value


def _conf_values(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep and not line.startswith(("[", "#")):
            values[key.strip()] = value.strip().strip('"')
    return values


def _password_matches(stored: str, password: str) -> bool:
    """`@ByteArray(сіль:хеш)`: PBKDF2-HMAC-SHA512, 100000 кіл, ключ 64 байти — так перевіряє сам qBittorrent."""
    body = stored.removeprefix("@ByteArray(").removesuffix(")")
    salt_b64, _, hash_b64 = body.partition(":")
    derived = hashlib.pbkdf2_hmac(
        "sha512",
        password.encode(),
        base64.b64decode(salt_b64),
        _PBKDF2_ITERATIONS,
        dklen=64,
    )
    return base64.b64decode(hash_b64) == derived


@dataclass
class FakeQbittorrent:
    """Один qBittorrent: юніт systemd, конфіг у tmp_path і веб-API, що живе за цим конфігом.

    Торенти лежать у «профілі» і переживають перезапуск. Вхід приймається лише з логіном і паролем із конфігу,
    записаного до старту юніта.
    """

    conf_path: Path
    running: bool = False
    torrents: list[str] = field(default_factory=list)
    # Скільки наступних запитів веб-API не відповідають (сервіс ще підіймається чи зламався).
    down_for: int = 0
    events: list[str] = field(default_factory=list)
    conf_at_start: list[str | None] = field(default_factory=list)
    conf_at_stop: list[str | None] = field(default_factory=list)
    requests: list[str] = field(default_factory=list)
    _conf_at_boot: str | None = None

    def _conf(self) -> str | None:
        return self.conf_path.read_text() if self.conf_path.exists() else None

    def systemctl(self, args: list[str]) -> str:
        assert args[-1] == "qbittorrent-nox.service", args
        command = args[0]
        if command == "is-active":
            return "active\n" if self.running else "inactive\n"
        if command == "stop":
            self.events.append("stop")
            self.conf_at_stop.append(self._conf())
            self.running = False
            return ""
        if command == "start":
            self.events.append("start")
            self.conf_at_start.append(self._conf())
            self._conf_at_boot = self._conf()
            self.running = True
            return ""
        raise AssertionError(f"неочікувана команда systemctl: {args}")

    def urlopen(
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> _Response:
        url = urllib.parse.urlsplit(request.full_url)
        conf = _conf_values(self._conf_at_boot or "")
        port = int(conf.get("WebUI\\Port", _DEFAULT_PORT))
        assert url.hostname == "127.0.0.1", url.hostname
        assert url.port == port, f"веб-інтерфейс слухає {port}, а не {url.port}"
        self.requests.append(f"{request.get_method()} {url.path}")
        if not self.running:
            raise urllib.error.URLError("connection refused")
        if self.down_for > 0:
            self.down_for -= 1
            raise urllib.error.URLError("connection refused")
        if url.path == "/api/v2/auth/login":
            assert isinstance(request.data, bytes)
            form = urllib.parse.parse_qs(request.data.decode())
            user = form["username"][0]
            password = form["password"][0]
            stored = conf.get("WebUI\\Password_PBKDF2", "")
            if (
                user == conf.get("WebUI\\Username", "admin")
                and stored
                and (_password_matches(stored, password))
            ):
                return _Response(b"Ok.", {"Set-Cookie": "SID=fake; HttpOnly; path=/"})
            return _Response(b"Fails.")
        assert request.get_header("Cookie") == "SID=fake", "запит без входу"
        if url.path == "/api/v2/torrents/info":
            body = ",".join(
                f'{{"hash": "{i:040x}", "name": "{name}", "progress": 1, "size": 1}}'
                for i, name in enumerate(self.torrents, start=1)
            )
            return _Response(f"[{body}]".encode())
        raise AssertionError(f"неочікуваний запит: {url.path}")


@dataclass
class FakeTorrServer:
    """TorrServer: `POST /settings` (get/set, set замінює налаштування цілком), `POST /torrents` (list), `GET /echo`."""

    port: int = 8090
    settings: dict[str, Any] = field(
        default_factory=lambda: {
            "CacheSize": 67108864,
            "ReaderReadAHead": 95,
            "PreloadCache": 50,
            "UseDisk": False,
            "TorrentsSavePath": "",
        }
    )
    torrents: list[str] = field(default_factory=list)
    down_for: int = 0
    rejects_set: bool = False
    requests: list[str] = field(default_factory=list)
    set_calls: list[dict[str, Any]] = field(default_factory=list)

    def urlopen(
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> io.BytesIO:
        url = urllib.parse.urlsplit(request.full_url)
        assert url.hostname == "127.0.0.1", url.hostname
        assert url.port == self.port, f"TorrServer слухає {self.port}, а не {url.port}"
        self.requests.append(f"{request.get_method()} {url.path}")
        if self.down_for > 0:
            self.down_for -= 1
            raise urllib.error.URLError("connection refused")
        if url.path == "/echo":
            return io.BytesIO(b"MatriX.141")
        assert isinstance(request.data, bytes)
        body = json.loads(request.data)
        if url.path == "/settings" and body["action"] == "get":
            return io.BytesIO(json.dumps(self.settings).encode())
        if url.path == "/settings" and body["action"] == "set":
            if self.rejects_set:
                raise urllib.error.HTTPError(
                    request.full_url, 500, "boom", Message(), io.BytesIO(b"boom")
                )
            self.set_calls.append(body["sets"])
            self.settings = dict(body["sets"])
            return io.BytesIO(b"")
        if url.path == "/torrents" and body["action"] == "list":
            listed = [
                {"hash": f"{i:040x}", "title": name}
                for i, name in enumerate(self.torrents, start=1)
            ]
            return io.BytesIO(json.dumps(listed).encode())
        raise AssertionError(f"неочікуваний запит: {url.path} {body}")
