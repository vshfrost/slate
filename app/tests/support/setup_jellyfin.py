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

    def add_user(self, admin: str, password: str) -> None:
        self.completed = True
        self.admin = admin
        self.password = password

    def urlopen(  # noqa: PLR0911 — маршрути фейка
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> io.BytesIO:
        if self.down:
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
        if token not in self.sessions:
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
