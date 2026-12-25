"""Фейковий Jellyfin для майстра `slate setup`: стартовий майстер, вхід адміна, бібліотеки, ключі API."""

import copy
import io
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from email.message import Message
from typing import Any

from tests.support.webhook_plugin import stored


def default_configuration() -> dict[str, Any]:
    """Налаштування нового користувача Jellyfin (скорочено): групування нема."""
    return {
        "AudioLanguagePreference": "",
        "SubtitleLanguagePreference": "",
        "SubtitleMode": "Default",
        "PlayDefaultAudioTrack": True,
        "GroupedFolders": [],
        "OrderedViews": [],
    }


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
    # Скільки разів Jellyfin попросили перечитати бібліотеки.
    refreshes: int = 0
    restarts: int = 0
    # Користувачі: ім'я → запис {Id, password, Policy}; адмін теж тут. Новий користувач, як у Jellyfin, бачить усі бібліотеки.
    users: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Старий Jellyfin міняє пароль за `/Users/<id>/Password`, новий — за `/Users/Password?userId=`.
    legacy_password_route: bool = False
    # Скільки наступних запитів Jellyfin не відповість (мережі нема) і скільки — після перезапуску.
    fail_next: int = 0
    restart_downtime: int = 0
    # Відповіді після перезапуску по черзі: `None` — з'єднання відхилено, число — HTTP-код. Порожньо — Jellyfin вже працює.
    restart_script: list[int | None] = field(default_factory=list)
    # Створення бібліотеки падає (Jellyfin відповідає 500) — збій після стартового майстра.
    fail_library_creation: bool = False
    # Jellyfin не приймає налаштування користувача (500).
    fail_user_configuration: bool = False
    # Імена користувачів, чиї налаштування записано, по одному на кожен запис; початкові налаштування — для порівняння.
    configuration_posts: list[str] = field(default_factory=list)
    initial_configurations: dict[str, dict[str, Any]] = field(default_factory=dict)

    def add_plugin(self, name: str, plugin_id: str) -> None:
        self.plugins[plugin_id] = {"Name": name, "Id": plugin_id, "Version": "18.0.0.0"}
        self.plugin_configs[plugin_id] = {}

    def add_user(self, admin: str, password: str) -> None:
        self.completed = True
        self.admin = admin
        self.password = password
        self._new_user(admin, password, administrator=True)

    def add_plain_user(
        self, name: str, password: str, configuration: dict[str, Any] | None = None
    ) -> None:
        self._new_user(name, password, administrator=False)
        if configuration is not None:
            self.users[name]["Configuration"] = copy.deepcopy(configuration)
            self.initial_configurations[name] = copy.deepcopy(configuration)

    @staticmethod
    def item_id(library: str) -> str:
        """Id бібліотеки в Jellyfin (`ItemId` у `/Library/VirtualFolders`)."""
        return f"item-{library}"

    def can_sign_in(self, name: str, password: str) -> bool:
        user = self.users.get(name)
        return user is not None and user["password"] == password

    def _new_user(self, name: str, password: str, *, administrator: bool) -> str:
        user_id = f"user-{len(self.users) + 1}"
        self.users[name] = {
            "Id": user_id,
            "password": password,
            "Policy": {
                "IsAdministrator": administrator,
                "EnableAllFolders": not administrator,
            },
            "Configuration": default_configuration(),
        }
        self.initial_configurations[name] = copy.deepcopy(
            self.users[name]["Configuration"]
        )
        return user_id

    def _by_id(self, request: urllib.request.Request, user_id: str) -> dict[str, Any]:
        for user in self.users.values():
            if user["Id"] == user_id:
                return user
        raise self._refused(request, 404, "Not Found")

    def urlopen(  # noqa: PLR0911, PLR0912 — маршрути фейка
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> io.BytesIO:
        if self.down:
            raise urllib.error.URLError("мережі нема")
        if self.fail_next > 0:
            self.fail_next -= 1
            raise urllib.error.URLError("мережі нема")
        if self.restarts and self.restart_script:
            code = self.restart_script.pop(0)
            if code is None:
                raise urllib.error.URLError("з'єднання відхилено")
            raise self._refused(request, code, "Service Unavailable")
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
        if route == "POST /Library/Refresh":
            self.refreshes += 1
            return io.BytesIO(b"")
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
        if url.path == "/Users" or url.path.startswith("/Users/"):
            return self._users(request, method, url.path, query, body)
        if route == "GET /Library/VirtualFolders":
            return self._json(
                [
                    {
                        "Name": name,
                        "ItemId": self.item_id(name),
                        "CollectionType": library["kind"],
                        "Locations": library["paths"],
                    }
                    for name, library in self.libraries.items()
                ]
            )
        if route == "POST /Library/VirtualFolders":
            if self.fail_library_creation:
                raise self._refused(request, 500, "Server Error")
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
        options = body.get("GenericOptions")
        self.plugin_configs[plugin_id] = (
            {**body, "GenericOptions": [stored(item) for item in options]}
            if isinstance(options, list)
            else body
        )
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
            self._new_user(body["Name"], body["Password"], administrator=True)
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
        if not self.completed or not self.can_sign_in(body["Username"], body["Pw"]):
            raise self._refused(request, 401, "Unauthorized")
        token = f"session-{len(self.sessions) + 1}"
        self.sessions[token] = body["Username"]
        return self._json({"AccessToken": token, "User": {"Name": body["Username"]}})

    def _require_session(self, request: urllib.request.Request) -> None:
        header = request.get_header("Authorization") or ""
        token = header.partition('Token="')[2].rstrip('"')
        if token not in self.sessions and token not in self.keys.values():
            raise self._refused(request, 401, "Unauthorized")

    def _users(
        self,
        request: urllib.request.Request,
        method: str,
        path: str,
        query: dict[str, list[str]],
        body: dict[str, Any],
    ) -> io.BytesIO:
        header = request.get_header("Authorization") or ""
        token = header.partition('Token="')[2].rstrip('"')
        if (
            token in self.sessions
            and not self.users[self.sessions[token]]["Policy"]["IsAdministrator"]
        ):
            raise self._refused(request, 403, "Forbidden")
        route = f"{method} {path}"
        if route == "GET /Users":
            return self._json([self._dto(name) for name in self.users])
        if route == "POST /Users/New":
            if body["Name"] in self.users:
                raise self._refused(request, 400, "Bad Request")
            self._new_user(
                body["Name"], body.get("Password") or "", administrator=False
            )
            return self._json(self._dto(body["Name"]))
        if route == "POST /Users/Password":
            if self.legacy_password_route:
                raise self._refused(request, 404, "Not Found")
            return self._password(
                request, self._by_id(request, query["userId"][0]), body
            )
        if route == "POST /Users/Configuration":
            if self.legacy_password_route:
                raise self._refused(request, 404, "Not Found")
            return self._configuration(
                request, self._by_id(request, query["userId"][0]), body
            )
        parts = path.split("/")  # ["", "Users", "<id>", "Password"]
        if (
            len(parts) == 4
            and method == "POST"
            and parts[3] in {"Password", "Configuration"}
        ):
            if not self.legacy_password_route:
                raise self._refused(request, 404, "Not Found")
            user = self._by_id(request, parts[2])
            if parts[3] == "Configuration":
                return self._configuration(request, user, body)
            return self._password(request, user, body)
        raise AssertionError(f"неочікуваний запит до Jellyfin: {route}")

    def _configuration(
        self,
        request: urllib.request.Request,
        user: dict[str, Any],
        body: dict[str, Any],
    ) -> io.BytesIO:
        if self.fail_user_configuration:
            raise self._refused(request, 500, "Server Error")
        # Як у Jellyfin: налаштування замінюються цілком, поля, яких нема в запиті, пропадають.
        user["Configuration"] = body
        name = next(n for n, u in self.users.items() if u is user)
        self.configuration_posts.append(name)
        return io.BytesIO(b"")

    def _password(
        self,
        request: urllib.request.Request,
        user: dict[str, Any],
        body: dict[str, Any],
    ) -> io.BytesIO:
        if body.get("ResetPassword"):
            user["password"] = ""
        elif body.get("CurrentPw", "") != user["password"]:
            raise self._refused(request, 403, "Forbidden")
        else:
            user["password"] = body["NewPw"]
        return io.BytesIO(b"")

    def _dto(self, name: str) -> dict[str, Any]:
        user = self.users[name]
        return {
            "Name": name,
            "Id": user["Id"],
            "Policy": user["Policy"],
            "Configuration": user["Configuration"],
        }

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
