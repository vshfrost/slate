"""Фейковий світ для `slate doctor`: systemd, база й усі сервіси, до яких ходить doctor, за одним `urlopen`.

Стан лежить у полях `World` і читається в момент запиту, тож сценарій ламає лише потрібне. Файл налаштувань і
`.strm` — справжні файли в `tmp_path`. Усі запити запам'ятовуються: тест бачить, що doctor нічого не пише.
"""

import io
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from email.message import Message
from pathlib import Path
from typing import Any

from application.ports.doctor import ProbeFailed
from application.ports.setup import LanAddress
from application.setup import webhook
from tests.support.webhook_plugin import stored

LAN_IP = "192.168.1.10"
PLUGIN_ID = "plugin-1"
BOT_ID = 777
GIB = 1024**3
LIBRARIES = (
    "Фільми",
    "Серіали",
    "Фільми (.strm)",
    "Серіали (.strm)",
    "Фільми (скачані)",
    "Серіали (скачані)",
)
UNITS = (
    "postgresql",
    "jellyfin",
    "torrserver",
    "prowlarr",
    "flaresolverr",
    "qbittorrent-nox",
    "slate-migrate",
    "slate-api",
    "slate-worker",
)

# Секрети тестового оточення: жоден із них не має потрапити у вивід.
SECRETS = {
    "SLATE_QBIT_PASSWORD": "qbit-p4ssw0rd",
    "SLATE_PROWLARR_API_KEY": "prowlarr-k3y-0001",
    "SLATE_JELLYFIN_API_KEY": "jellyfin-k3y-0002",
    "SLATE_JELLYFIN_WEBHOOK_SECRET": "webhook-s3cret-0003",
    "SLATE_TELEGRAM_BOT_TOKEN": "123456:telegram-t0ken-0004",
}
DATABASE_PASSWORD = "db-p4ssw0rd-0005"  # noqa: S105 — тестовий пароль


class Reply:
    def __init__(
        self, status: int = 200, body: Any = None, headers: dict[str, str] | None = None
    ) -> None:
        self.status = status
        self.headers = headers or {}
        if isinstance(body, bytes):
            self.body = body
        elif isinstance(body, str):
            self.body = body.encode()
        else:
            self.body = json.dumps(body).encode()


class _Response(io.BytesIO):
    def __init__(self, reply: Reply) -> None:
        super().__init__(reply.body)
        self.headers = Message()
        for name, value in reply.headers.items():
            self.headers[name] = value


Route = Callable[[urllib.request.Request], Reply]


class FakeWeb:
    """Один `urlopen` на всі сервіси: маршрут — метод і адреса без запиту. Без маршруту — «з'єднання відмовлено»."""

    def __init__(self) -> None:
        self.routes: dict[tuple[str, str], Route] = {}
        self.requests: list[str] = []

    def on(self, method: str, url: str, route: Route) -> None:
        self.routes[(method, url)] = route

    def urlopen(
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> _Response:
        method = request.get_method()
        address = request.full_url
        self.requests.append(f"{method} {address}")
        route = self.routes.get((method, address.partition("?")[0]))
        if route is None:
            raise urllib.error.URLError("connection refused")
        reply = route(request)
        if reply.status >= 400:
            raise urllib.error.HTTPError(
                address, reply.status, "", Message(), io.BytesIO(reply.body)
            )
        return _Response(reply)

    def asked(self, fragment: str) -> list[str]:
        return [line for line in self.requests if fragment in line]


class FakeDatabase:
    def __init__(self) -> None:
        self.heads = ("0016",)
        self.current: tuple[str, ...] = ("0016",)
        self.down = False
        # Несподівана помилка (не `ProbeFailed`) з паролем бази в тексті.
        self.crash = False
        self.urls: list[str] = []
        # Ліміт скачувань у налаштуваннях бази; `None` — ще не збережено.
        self.limit_gb: int | None = None

    def installed_heads(self) -> tuple[str, ...]:
        return self.heads

    def current_revisions(self, url: str) -> tuple[str, ...]:
        self.urls.append(url)
        if self.crash:
            raise RuntimeError(f"збій у драйвері бази {url}")
        if self.down:
            raise ProbeFailed(f"не вдалося з'єднатися з {url}")
        return self.current

    def download_limit_gb(self, url: str) -> int | None:
        return self.limit_gb


def _header(request: urllib.request.Request, name: str) -> str:
    return request.get_header(name.capitalize()) or ""


def _token(request: urllib.request.Request) -> str:
    found = re.search(r'Token="([^"]*)"', _header(request, "Authorization"))
    return found.group(1) if found else ""


@dataclass
class World:
    """Справний сервер зі всім налаштованим; сценарії ламають окремі частини."""

    root: Path
    web: FakeWeb = field(default_factory=FakeWeb)
    database: FakeDatabase = field(default_factory=FakeDatabase)
    euid: int = 0
    env_exists: bool = True
    real_database: bool = False
    env_before: bytes | None = None
    inactive: set[str] = field(default_factory=set)
    systemctl_calls: list[list[str]] = field(default_factory=list)
    lan: list[str] = field(default_factory=lambda: [LAN_IP])
    env: dict[str, str] = field(default_factory=dict)
    down: set[str] = field(default_factory=set)
    # Сервіс відповідає помилкою сервера (HTTP 503) і не встигає відповісти.
    failing: set[str] = field(default_factory=set)
    slow: set[str] = field(default_factory=set)
    # qBittorrent
    qbit_login: tuple[str, str] = ("slate", SECRETS["SLATE_QBIT_PASSWORD"])
    qbit_free: int = 500 * GIB
    qbit_torrents: list[dict[str, Any]] = field(default_factory=list)
    # Prowlarr
    indexers: list[dict[str, Any]] = field(
        default_factory=lambda: [
            {"name": "RuTracker", "enable": True, "privacy": "private"}
        ]
    )
    # Jellyfin: ключ → роль
    jellyfin_keys: dict[str, str] = field(
        default_factory=lambda: {SECRETS["SLATE_JELLYFIN_API_KEY"]: "admin"}
    )
    libraries: set[str] = field(default_factory=lambda: set(LIBRARIES))
    plugins: list[dict[str, Any]] = field(
        default_factory=lambda: [{"Name": "Webhook", "Id": PLUGIN_ID}]
    )
    webhook_options: list[dict[str, Any]] = field(default_factory=list)
    # Telegram
    bot_token: str = SECRETS["SLATE_TELEGRAM_BOT_TOKEN"]
    bot_sees_all: bool = False
    bot_status: str | None = "member"
    # Підсумок запуску
    output: str = ""
    code: int | None = None

    def __post_init__(self) -> None:
        self.env = {
            "SLATE_DATABASE_URL": f"postgresql+psycopg://slate:{DATABASE_PASSWORD}@127.0.0.1:5432/slate",
            "SLATE_QBIT_URL": "http://127.0.0.1:8080",
            "SLATE_QBIT_USER": self.qbit_login[0],
            "SLATE_TORRSERVER_URL": "http://127.0.0.1:8090",
            "SLATE_PROWLARR_URL": "http://127.0.0.1:9696",
            "SLATE_JELLYFIN_URL": "http://127.0.0.1:8096",
            "SLATE_STREAM_BASE_URL": f"http://{LAN_IP}:8090",
            "SLATE_STRM_DIR": str(self.root / "strm"),
            "SLATE_TELEGRAM_CHAT_ID": "-1001234567890",
            **SECRETS,
        }
        self.webhook_options = [self.expected_webhook()]
        self._routes()

    @property
    def env_path(self) -> Path:
        return self.root / "slate.env"

    def expected_webhook(self) -> dict[str, Any]:
        return webhook.hook_option(
            "http://127.0.0.1:8000/jellyfin/webhook",
            SECRETS["SLATE_JELLYFIN_WEBHOOK_SECRET"],
        )

    def write_env(self) -> None:
        if self.env_exists:
            lines = [f"{key}={value}" for key, value in self.env.items() if value]
            self.env_path.write_text("\n".join(lines) + "\n")
            self.env_path.chmod(0o600)

    def systemctl(self, args: list[str]) -> str:
        self.systemctl_calls.append(args)
        if args[0] == "is-active" and args[1] not in self.inactive:
            return "active\n"
        return "inactive\n"

    def geteuid(self) -> int:
        return self.euid

    def lan_addresses(self) -> list[LanAddress]:
        return [LanAddress(address, 24, dynamic=False) for address in self.lan]

    # --- маршрути сервісів ---------------------------------------------------

    def _guard(self, name: str, route: Route) -> Route:
        def guarded(request: urllib.request.Request) -> Reply:
            if name in self.down:
                raise urllib.error.URLError(f"refused: {request.full_url}")
            if name in self.slow:
                raise TimeoutError("timed out")
            if name in self.failing:
                return Reply(status=503)
            return route(request)

        return guarded

    def _on(self, name: str, method: str, url: str, route: Route) -> None:
        self.web.on(method, url, self._guard(name, route))

    def _routes(self) -> None:
        self._on(
            "torrserver",
            "POST",
            "http://127.0.0.1:8090/torrents",
            lambda _: Reply(body=[]),
        )
        self._qbit_routes(8080)
        self._on(
            "prowlarr", "GET", "http://127.0.0.1:9696/api/v1/indexer", self._prowlarr
        )
        jellyfin = "http://127.0.0.1:8096"
        self._on(
            "jellyfin", "GET", f"{jellyfin}/Library/VirtualFolders", self._libraries
        )
        self._on("jellyfin", "GET", f"{jellyfin}/Plugins", self._plugins)
        self._on(
            "jellyfin",
            "GET",
            f"{jellyfin}/Plugins/{PLUGIN_ID}/Configuration",
            lambda _: Reply(
                body={"GenericOptions": [stored(o) for o in self.webhook_options]}
            ),
        )
        self._on(
            "tvmaze",
            "GET",
            "https://api.tvmaze.com/lookup/shows",
            lambda _: Reply(body={"id": 82}),
        )
        self._on(
            "wikidata",
            "GET",
            "https://query.wikidata.org/sparql",
            lambda _: Reply(body={"results": {"bindings": []}}),
        )
        bot = f"https://api.telegram.org/bot{self.bot_token}"
        self._on("telegram", "POST", f"{bot}/getMe", self._get_me)
        self._on("telegram", "POST", f"{bot}/getChatMember", self._chat_member)

    def move_qbit(self, port: int) -> None:
        """qBittorrent слухає інший порт, і slate налаштований на нього."""
        self.env["SLATE_QBIT_URL"] = f"http://127.0.0.1:{port}"
        self._qbit_routes(port)

    def _qbit_routes(self, port: int) -> None:
        qbit = f"http://127.0.0.1:{port}/api/v2"
        self._on("qbittorrent", "POST", f"{qbit}/auth/login", self._qbit_login)
        self._on(
            "qbittorrent",
            "GET",
            f"{qbit}/sync/maindata",
            lambda _: Reply(
                body={"server_state": {"free_space_on_disk": self.qbit_free}}
            ),
        )
        self._on("qbittorrent", "GET", f"{qbit}/torrents/info", self._qbit_torrents)

    def _qbit_login(self, request: urllib.request.Request) -> Reply:
        body = request.data
        assert isinstance(body, bytes)
        form = urllib.parse.parse_qs(body.decode())
        given = (form.get("username", [""])[0], form.get("password", [""])[0])
        if given != self.qbit_login:
            return Reply(body="Fails.")
        return Reply(body="Ok.", headers={"Set-Cookie": "SID=session-1; HttpOnly"})

    def _qbit_torrents(self, request: urllib.request.Request) -> Reply:
        if _header(request, "Cookie") != "SID=session-1":
            return Reply(403, "Forbidden")
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
        wanted = query.get("category", [None])[0]
        return Reply(
            body=[
                t
                for t in self.qbit_torrents
                if wanted is None or t["category"] == wanted
            ]
        )

    def _prowlarr(self, request: urllib.request.Request) -> Reply:
        if _header(request, "X-Api-Key") != SECRETS["SLATE_PROWLARR_API_KEY"]:
            return Reply(401, "Unauthorized")
        return Reply(body=self.indexers)

    def _role(self, request: urllib.request.Request) -> str | None:
        return self.jellyfin_keys.get(_token(request))

    def _libraries(self, request: urllib.request.Request) -> Reply:
        role = self._role(request)
        if role is None:
            return Reply(401, "Unauthorized")
        if role != "admin":
            return Reply(403, "Forbidden")
        return Reply(body=[{"Name": name} for name in sorted(self.libraries)])

    def _plugins(self, request: urllib.request.Request) -> Reply:
        if self._role(request) is None:
            return Reply(401, "Unauthorized")
        return Reply(body=self.plugins)

    def _get_me(self, request: urllib.request.Request) -> Reply:
        return Reply(
            body={
                "ok": True,
                "result": {
                    "id": BOT_ID,
                    "username": "slate_bot",
                    "can_read_all_group_messages": self.bot_sees_all,
                },
            }
        )

    def _chat_member(self, request: urllib.request.Request) -> Reply:
        if self.bot_status is None:
            return Reply(
                400, {"ok": False, "description": "Bad Request: chat not found"}
            )
        return Reply(body={"ok": True, "result": {"status": self.bot_status}})

    def unknown_telegram_token(self) -> None:
        """Telegram не знає токена: getMe — 401, як у справжнього Bot API."""
        self.web.routes = {
            key: route
            for key, route in self.web.routes.items()
            if "api.telegram.org" not in key[1]
        }
        self.web.on(
            "POST",
            f"https://api.telegram.org/bot{self.env['SLATE_TELEGRAM_BOT_TOKEN']}/getMe",
            lambda _: Reply(401, {"ok": False, "description": "Unauthorized"}),
        )


@dataclass(frozen=True, slots=True)
class Entry:
    """Один рядок виводу doctor: рівень, текст і рядки «що зробити» під ним."""

    level: str
    text: str
    advice: list[str]


LEVELS = ("ок", "попередження", "проблема")


def parse_output(text: str) -> list[Entry]:
    entries: list[Entry] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if line[0].isspace():
            entries[-1].advice.append(line.strip())
            continue
        level, _, rest = line.partition(" ")
        entries.append(Entry(level, rest.strip(), []))
    return entries
