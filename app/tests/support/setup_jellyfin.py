"""Фейковий Jellyfin для майстра `slate setup`: стартовий майстер, вхід адміна, бібліотеки, ключі API."""

import io
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from email.message import Message
from typing import Any


@dataclass
class FakeJellyfinServer:
    """Підроблений `urlopen` Jellyfin: стан сервера й журнал викликів (без паролів у журналі)."""

    host: str = "127.0.0.1:8096"
    completed: bool = False
    down: bool = False
    admin: str = ""
    password: str = ""
    startup: dict[str, Any] = field(default_factory=dict)
    # Пароль, який дійшов до сервера в запиті створення адміна.
    password_sent_on_create: str = ""
    libraries: dict[str, dict[str, Any]] = field(default_factory=dict)
    keys: dict[str, str] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)
    sessions: dict[str, str] = field(default_factory=dict)
    # Плагіни: активні (id → запис) і встановлені, що чекають перезапуску; каталог пакетів: назва → GUID.
    plugins: dict[str, dict[str, Any]] = field(default_factory=dict)
    pending_plugins: dict[str, dict[str, Any]] = field(default_factory=dict)
    catalog: dict[str, str] = field(
        default_factory=lambda: {"Webhook": "71552a5a-5c5c-4350-a2ae-ebe451a30173"}
    )
    plugin_configs: dict[str, dict[str, Any]] = field(default_factory=dict)
    install_requests: list[dict[str, str]] = field(default_factory=list)
    configuration_writes: int = 0
    restarts: int = 0
    # Скільки наступних запитів Jellyfin не відповість (мережі нема) і скільки — після перезапуску.
    fail_next: int = 0
    restart_downtime: int = 0

    def add_plugin(self, name: str, plugin_id: str) -> None:
        self.plugins[plugin_id] = {"Name": name, "Id": plugin_id, "Version": "18.0.0.0"}
        self.plugin_configs[plugin_id] = {}

    def add_user(self, admin: str, password: str) -> None:
        self.completed = True
        self.admin = admin
        self.password = password

    def urlopen(  # noqa: PLR0911, PLR0912 — маршрути фейка
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> io.BytesIO:
        if self.down:
            raise urllib.error.URLError("мережі нема")
        if self.fail_next > 0:
            self.fail_next -= 1
            raise urllib.error.URLError("мережі нема")
        url = urllib.parse.urlsplit(request.full_url)
        assert url.netloc == self.host, f"не та адреса Jellyfin: {url.netloc}"
        method = request.get_method()
        self.calls.append(f"{method} {url.path}")
        data = request.data
        assert data is None or isinstance(data, bytes)
        body: Any = json.loads(data) if data else {}
        query = urllib.parse.parse_qs(url.query)
        route = f"{method} {url.path}"
        if route == "GET /System/Info/Public":
            return self._json({"StartupWizardCompleted": self.completed})
        if url.path.startswith("/Startup/"):
            return self._startup(request, route, body)
        if route == "POST /Users/AuthenticateByName":
            return self._sign_in(request, body)
        self._require_session(request)
        if route == "GET /Plugins":
            return self._json(list(self.plugins.values()))
        if route == "POST /System/Restart":
            self.restarts += 1
            self.plugins.update(self.pending_plugins)
            self.pending_plugins.clear()
            self.fail_next = self.restart_downtime
            return io.BytesIO(b"")
        if url.path.startswith("/Packages/Installed/") and method == "POST":
            return self._install(url.path.rsplit("/", 1)[1], query)
        if url.path.startswith("/Plugins/") and url.path.endswith("/Configuration"):
            return self._plugin_configuration(request, method, url.path, body)
        if route == "GET /Library/VirtualFolders":
            return self._json(
                [
                    {
                        "Name": name,
                        "CollectionType": library["kind"],
                        "Locations": library["paths"],
                    }
                    for name, library in self.libraries.items()
                ]
            )
        if route == "POST /Library/VirtualFolders":
            name = query["name"][0]
            paths = [item["Path"] for item in body["LibraryOptions"]["PathInfos"]]
            self.libraries[name] = {"kind": query["collectionType"][0], "paths": paths}
            return io.BytesIO(b"")
        if route == "GET /Auth/Keys":
            return self._json(
                {
                    "Items": [
                        {"AppName": app, "AccessToken": token}
                        for app, token in self.keys.items()
                    ]
                }
            )
        if route == "POST /Auth/Keys":
            self.keys[query["app"][0]] = f"issued-key-{len(self.keys) + 1}"
            return io.BytesIO(b"")
        raise AssertionError(f"неочікуваний запит до Jellyfin: {route}")

    def _install(self, name: str, query: dict[str, list[str]]) -> io.BytesIO:
        guid = query.get("assemblyGuid", [""])[0]
        self.install_requests.append({"name": name, "guid": guid})
        if self.catalog.get(name) != guid:
            raise urllib.error.HTTPError(
                "", 404, "Not Found", Message(), io.BytesIO(b"")
            )
        plugin_id = guid
        self.pending_plugins[plugin_id] = {
            "Name": name,
            "Id": plugin_id,
            "Version": "18.0.0.0",
        }
        self.plugin_configs.setdefault(plugin_id, {})
        return io.BytesIO(b"")

    def _plugin_configuration(
        self,
        request: urllib.request.Request,
        method: str,
        path: str,
        body: dict[str, Any],
    ) -> io.BytesIO:
        plugin_id = path.split("/")[2]
        if plugin_id not in self.plugins:
            raise self._refused(request, 404, "Not Found")
        if method == "GET":
            return self._json(self.plugin_configs[plugin_id])
        self.plugin_configs[plugin_id] = body
        self.configuration_writes += 1
        return io.BytesIO(b"")

    def _startup(
        self, request: urllib.request.Request, route: str, body: dict[str, Any]
    ) -> io.BytesIO:
        if self.completed:
            raise self._refused(request, 401, "Unauthorized")
        if route == "POST /Startup/Configuration":
            self.startup["configuration"] = body
        elif route == "GET /Startup/User":
            return self._json({"Name": "", "Password": ""})
        elif route == "POST /Startup/User":
            self.startup["admin"] = body["Name"]
            self.admin = body["Name"]
            self.password = self.password_sent_on_create = body["Password"]
        elif route == "POST /Startup/RemoteAccess":
            self.startup["remote_access"] = body
        elif route == "POST /Startup/Complete":
            self.completed = True
        else:
            raise AssertionError(f"неочікуваний запит до Jellyfin: {route}")
        return io.BytesIO(b"")

    def _sign_in(
        self, request: urllib.request.Request, body: dict[str, Any]
    ) -> io.BytesIO:
        if not self.completed or (body["Username"], body["Pw"]) != (
            self.admin,
            self.password,
        ):
            raise self._refused(request, 401, "Unauthorized")
        token = f"session-{len(self.sessions) + 1}"
        self.sessions[token] = self.admin
        return self._json({"AccessToken": token, "User": {"Name": self.admin}})

    def _require_session(self, request: urllib.request.Request) -> None:
        header = request.get_header("Authorization") or ""
        token = header.partition('Token="')[2].rstrip('"')
        if token not in self.sessions and token not in self.keys.values():
            raise self._refused(request, 401, "Unauthorized")

    @staticmethod
    def _json(value: Any) -> io.BytesIO:
        return io.BytesIO(json.dumps(value).encode())

    @staticmethod
    def _refused(
        request: urllib.request.Request, status: int, reason: str
    ) -> urllib.error.HTTPError:
        return urllib.error.HTTPError(
            request.full_url, status, reason, Message(), io.BytesIO(b"")
        )
