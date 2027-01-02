"""Фейковий Prowlarr API для майстра `slate setup`: теги, проксі, схеми й індексатори, без мережі."""

import copy
import io
import json
import urllib.error
import urllib.parse
import urllib.request
from email.message import Message
from typing import Any

_HOST = "127.0.0.1:9696"
_PREFIX = "/api/v1/"


def schema(
    name: str, *, privacy: str = "public", account: bool = False
) -> dict[str, Any]:
    """Шаблон індексатора з `GET /indexer/schema`, як його віддає Prowlarr; `account` — з полями логіна й пароля."""
    slug = name.lower()
    template: dict[str, Any] = {
        "id": 0,
        "name": name,
        "definitionName": slug,
        "implementation": "Cardigann",
        "implementationName": "Cardigann",
        "configContract": "CardigannSettings",
        "protocol": "torrent",
        "privacy": privacy,
        "enable": False,
        "appProfileId": 0,
        "priority": 25,
        "tags": [],
        "fields": [
            {"name": "definitionFile", "value": slug},
            {"name": "baseUrl", "value": f"https://{slug}.example/"},
        ],
    }
    if account:
        template["fields"] += [
            {"name": "username", "value": ""},
            {"name": "password", "value": ""},
        ]
    return template


class FakeProwlarrApi:
    """Prowlarr на 127.0.0.1:9696: чужий ключ — 401, `down` — мережі нема, `refusals` — індексатор не пройшов перевірку."""

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key
        self.down = False
        self.keys_seen: list[str] = []
        self.schemas: list[dict[str, Any]] = []
        self.refusals: dict[str, str] = {}
        # Відповідь 400 на підключення проксі FlareSolverr: тіло як є; `None` — приймає.
        self.proxy_refusal: Any = None
        # Скільки секунд Prowlarr перевіряє FlareSolverr перед відповіддю на `POST indexerProxy`.
        self.proxy_delay = 0.0
        # Ліміт очікування, з яким клієнт зробив кожен запит: (метод, шлях) → ліміти.
        self.timeouts: dict[tuple[str, str], list[float | None]] = {}
        # Дійсні логін і пароль індексаторів з акаунтом: назва → (логін, пароль).
        self.logins: dict[str, tuple[str, str]] = {}
        # `GET /indexerstatus`: стани трекерів, які Prowlarr тимчасово не питає.
        self.statuses: list[dict[str, Any]] = []
        # Перевірка трекера (`POST /indexer/test`): id → текст відмови 400; `slow` — id, що не встигають за ліміт;
        # `checking` — викликається на початку кожної перевірки; `tested` — тіла, які прийшли на перевірку.
        self.test_failures: dict[int, str] = {}
        self.slow: set[int] = set()
        self.checking: Any = None
        self.tested: list[dict[str, Any]] = []
        self.tags: list[dict[str, Any]] = []
        self.proxies: list[dict[str, Any]] = []
        self.indexers: list[dict[str, Any]] = []
        # Вхід у Prowlarr (`/config/host`): типово без входу, як у щойно поставленого.
        self.host_config: dict[str, Any] = {
            "id": 1,
            "authenticationMethod": "none",
            "authenticationRequired": "enabled",
            "username": "",
            "password": "",
        }
        self.login_changes = 0
        # Адреса, на якій Prowlarr слухає після останнього (пере)запуску.
        self.listening = "*"

    def set_own_login(self, username: str, password: str) -> None:
        self.host_config.update(
            authenticationMethod="forms", username=username, password=password
        )

    def urlopen(
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> io.BytesIO:
        if self.down:
            raise urllib.error.URLError("мережі нема")
        url = urllib.parse.urlsplit(request.full_url)
        assert url.netloc == _HOST, "не та адреса Prowlarr"
        assert url.path.startswith(_PREFIX), url.path
        key = request.get_header("X-api-key") or ""
        self.keys_seen.append(key)
        if key != self.api_key:
            raise self._refused(request, 401, {"error": "Unauthorized"})
        route = (request.get_method(), url.path.removeprefix(_PREFIX))
        self.timeouts.setdefault(route, []).append(timeout)
        if route == ("POST", "indexerProxy"):
            if self.proxy_refusal is not None:
                raise self._refused(request, 400, self.proxy_refusal)
            if timeout is not None and timeout < self.proxy_delay:
                raise TimeoutError("timed out")
        body: Any = (
            json.loads(request.data) if isinstance(request.data, bytes) else None
        )
        return self._answer(self._handle(request, route, body))

    def _handle(  # noqa: PLR0911, PLR0912 — таблиця маршрутів
        self, request: urllib.request.Request, route: tuple[str, str], body: Any
    ) -> Any:
        match route:
            case ("GET", "system/status"):
                return {"version": "2.0.0"}
            case ("GET", "config/host"):
                return {**self.host_config, "password": ""}
            case ("PUT", "config/host/1"):
                return self._change_host(body)
            case ("GET", "tag"):
                return self.tags
            case ("POST", "tag"):
                tag = {"id": len(self.tags) + 1, "label": body["label"]}
                self.tags.append(tag)
                return tag
            case ("GET", "indexerProxy"):
                return self.proxies
            case ("POST", "indexerProxy"):
                proxy = {**body, "id": len(self.proxies) + 1}
                self.proxies.append(proxy)
                return proxy
            case ("GET", "indexer/schema"):
                return copy.deepcopy(self.schemas)
            case ("GET", "indexer"):
                return self.indexers
            case ("GET", "indexerstatus"):
                return self.statuses
            case ("POST", "indexer/test"):
                return self._test_indexer(request, body)
            case ("GET", path) if path.startswith("indexer/"):
                return self._indexer(request, int(path.removeprefix("indexer/")))
            case ("POST", "indexer"):
                return self._add_indexer(request, body)
            case ("DELETE", path) if path.startswith("indexer/"):
                return self._remove_indexer(int(path.removeprefix("indexer/")))
        raise AssertionError(f"неочікуваний запит до Prowlarr: {route}")

    def _change_host(self, body: dict[str, Any]) -> dict[str, Any]:
        assert body["id"] == 1
        if body.get("password"):
            assert body["password"] == body["passwordConfirmation"]
        self.login_changes += 1
        self.host_config.update(
            {k: v for k, v in body.items() if k != "passwordConfirmation"}
        )
        return {**self.host_config, "password": ""}

    def _add_indexer(
        self, request: urllib.request.Request, body: dict[str, Any]
    ) -> Any:
        template = next(
            (
                s
                for s in self.schemas
                if s["definitionName"] == body.get("definitionName")
            ),
            None,
        )
        assert template is not None, f"індексатора нема у схемах: {body}"
        # Тіло — схема з увімкненням, профілем і тегами; решта полів лишається як у схемі.
        for field, value in template.items():
            if field not in {"id", "enable", "appProfileId", "tags", "fields"}:
                assert body.get(field) == value, f"поле {field} не за схемою"
        assert _without_login(body["fields"]) == _without_login(template["fields"])
        assert body["enable"] is True
        login = _login(body["fields"])
        if login is not None and self.logins.get(body["name"]) != login:
            raise self._refused(
                request,
                400,
                [{"propertyName": "", "errorMessage": "Invalid username or password"}],
            )
        if body["name"] in self.refusals:
            raise self._refused(
                request,
                400,
                [{"propertyName": "", "errorMessage": self.refusals[body["name"]]}],
            )
        indexer = {
            **body,
            "id": max((i["id"] for i in self.indexers), default=0) + 1,
        }
        self.indexers.append(indexer)
        return indexer

    def _indexer(self, request: urllib.request.Request, indexer_id: int) -> Any:
        found = next((i for i in self.indexers if i["id"] == indexer_id), None)
        if found is None:
            raise self._refused(request, 404, {"message": "NotFound"})
        return copy.deepcopy(found)

    def _test_indexer(self, request: urllib.request.Request, body: Any) -> Any:
        """Перевірка не міняє нічого: успіх — порожній `{}`, відмова — 400 з текстом, що може нести ключ."""
        self.tested.append(copy.deepcopy(body))
        if self.checking is not None:
            self.checking()
        if body["id"] in self.slow:
            raise TimeoutError("timed out")
        if body["id"] in self.test_failures:
            raise self._refused(
                request,
                400,
                [
                    {
                        "propertyName": "",
                        "errorMessage": self.test_failures[body["id"]],
                    }
                ],
            )
        return {}

    def _remove_indexer(self, indexer_id: int) -> dict[str, Any]:
        assert any(i["id"] == indexer_id for i in self.indexers), (
            "такого індексатора нема"
        )
        self.indexers = [i for i in self.indexers if i["id"] != indexer_id]
        return {}

    @staticmethod
    def _answer(result: Any) -> io.BytesIO:
        return io.BytesIO(json.dumps(result).encode())

    @staticmethod
    def _refused(
        request: urllib.request.Request, status: int, body: Any
    ) -> urllib.error.HTTPError:
        return urllib.error.HTTPError(
            request.full_url,
            status,
            "refused",
            Message(),
            io.BytesIO(json.dumps(body).encode()),
        )


_LOGIN_FIELDS = {"username", "password"}


def _without_login(fields: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [f for f in fields if f["name"] not in _LOGIN_FIELDS]


def _login(fields: list[dict[str, Any]]) -> tuple[str, str] | None:
    """Логін і пароль з полів індексатора; полів нема (публічний) → `None`."""
    values = {
        f["name"]: f.get("value", "") for f in fields if f["name"] in _LOGIN_FIELDS
    }
    if not values:
        return None
    return values.get("username", ""), values.get("password", "")
