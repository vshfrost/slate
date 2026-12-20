"""Prowlarr для майстра: ключ із config.xml і API v1 (проксі FlareSolverr, індексатори)."""

import copy
import http.client
import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import Any

from application.ports.setup import IndexerOffer, ProwlarrServer
from application.setup.wizard import SetupError
from infrastructure.setup.qbittorrent import run_systemctl

DEFAULT_CONFIG = Path("/var/lib/prowlarr/config.xml")
TAG_LABEL = "flaresolverr"
# Стандартний профіль застосунків Prowlarr.
_APP_PROFILE = 1
_API_KEY = re.compile(r"<ApiKey>\s*([^<\s]+)\s*</ApiKey>")
_BIND_ADDRESS = re.compile(r"<BindAddress>([^<]*)</BindAddress>")
LOCAL_URL = "http://127.0.0.1:9696"
_RESTART_PAUSE = 2.0
_UNCLEAR = "Prowlarr відхилив індексатор"
# Prowlarr при підключенні сам перевіряє FlareSolverr (його requestTimeout — 60 с): чекаємо довше.
_FLARESOLVERR_TIMEOUT = 70.0
_FLARESOLVERR_ADVICE = "Перевір FlareSolverr: journalctl -u flaresolverr -n 50, потім повтори: slate setup prowlarr"


class ProwlarrSetup:
    def __init__(  # noqa: PLR0913 — підміни для тестів
        self,
        config_path: Path = DEFAULT_CONFIG,
        *,
        urlopen: Callable[..., Any] = urllib.request.urlopen,
        timeout: float = 10.0,
        systemctl: Callable[[list[str]], str] = run_systemctl,
        sleep: Callable[[float], None] = time.sleep,
        attempts: int = 30,
    ) -> None:
        self._config_path = config_path
        self._urlopen = urlopen
        self._timeout = timeout
        self._systemctl = systemctl
        self._sleep = sleep
        self._attempts = attempts

    def _read_config(self) -> str:
        try:
            return self._config_path.read_text()
        except FileNotFoundError:
            raise SetupError(
                f"Нема {self._config_path}: Prowlarr ще не запускався. "
                "Запусти його (systemctl start prowlarr), зачекай кілька секунд і повтори: slate setup prowlarr"
            ) from None
        except OSError as error:
            raise SetupError(
                f"Не вдалося прочитати {self._config_path} ({type(error).__name__}). "
                "Запускай майстер від root: slate setup prowlarr"
            ) from None

    def read_api_key(self) -> str:
        found = _API_KEY.search(self._read_config())
        if found is None:
            raise SetupError(
                f"У {self._config_path} нема ApiKey. Перезапусти Prowlarr (systemctl restart prowlarr) і повтори: slate setup prowlarr"
            )
        return found.group(1)

    def connect(self, base_url: str, api_key: str) -> ProwlarrServer:
        return _ProwlarrApi(base_url.rstrip("/"), api_key, self._urlopen, self._timeout)

    def bind_address(self) -> str:
        found = _BIND_ADDRESS.search(self._read_config())
        return found.group(1).strip() if found else "*"

    def set_bind_address(self, address: str) -> bool:
        text = self._read_config()
        tag = f"<BindAddress>{address}</BindAddress>"
        if _BIND_ADDRESS.search(text):
            updated = _BIND_ADDRESS.sub(tag, text, count=1)
        else:
            updated = text.replace("</Config>", f"  {tag}\n</Config>", 1)
        if updated == text:
            return False
        try:
            # Тим самим файлом: власник і права лишаються Prowlarr'овими.
            self._config_path.write_text(updated)
        except OSError as error:
            raise SetupError(
                f"Не вдалося записати {self._config_path} ({type(error).__name__}). Запускай від root"
            ) from None
        return True

    def restart(self) -> bool:
        try:
            self._systemctl(["restart", "prowlarr"])
        except SetupError:
            return False
        request = urllib.request.Request(  # noqa: S310 — адреса локального Prowlarr
            f"{LOCAL_URL}/api/v1/system/status",
            headers={"X-Api-Key": self.read_api_key()},
        )
        for attempt in range(self._attempts):
            if attempt:
                self._sleep(_RESTART_PAUSE)
            try:
                with self._urlopen(request, timeout=self._timeout):
                    return True
            except OSError, http.client.HTTPException:
                continue
        return False


class _Refused(Exception):
    """Prowlarr відповів 400: причини з тіла відповіді."""


class _ProwlarrApi:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        urlopen: Callable[..., Any],
        timeout: float,
    ) -> None:
        self._base_url = base_url
        self._api_key = api_key
        self._urlopen = urlopen
        self._timeout = timeout
        self._schemas: list[dict[str, Any]] | None = None

    def _call(
        self, method: str, path: str, body: Any = None, *, timeout: float | None = None
    ) -> Any:
        """Ключ іде лише в заголовку; жодна помилка його не містить."""
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(  # noqa: S310 — адреса локального Prowlarr
            f"{self._base_url}/api/v1/{path}",
            data=data,
            method=method,
            headers={"X-Api-Key": self._api_key, "Content-Type": "application/json"},
        )
        try:
            with self._urlopen(request, timeout=timeout or self._timeout) as answer:
                raw = answer.read()
            return json.loads(raw) if raw else None
        except urllib.error.HTTPError as error:
            with error:
                if error.code == HTTPStatus.UNAUTHORIZED:
                    raise SetupError(
                        "Prowlarr не прийняв ключ із config.xml. Перезапусти Prowlarr і повтори: slate setup prowlarr"
                    ) from None
                if error.code == HTTPStatus.BAD_REQUEST:
                    raise _Refused(_reason(error)) from None
                reason = f"HTTP {error.code}"
        except (OSError, http.client.HTTPException, ValueError) as error:
            reason = type(error).__name__
        raise SetupError(
            f"Prowlarr недоступний ({reason}). Перевір службу (systemctl status prowlarr) і повтори: slate setup prowlarr"
        )

    def ensure_flaresolverr(self, url: str) -> int:
        tags = self._call("GET", "tag")
        tag = next((t for t in tags if t["label"] == TAG_LABEL), None)
        if tag is None:
            tag = self._call("POST", "tag", {"label": TAG_LABEL})
        proxies = self._call("GET", "indexerProxy")
        if not any(p.get("implementation") == "FlareSolverr" for p in proxies):
            self._add_flaresolverr(url, tag["id"])
        return int(tag["id"])

    def _add_flaresolverr(self, url: str, tag_id: int) -> None:
        body = {
            "name": "FlareSolverr",
            "implementation": "FlareSolverr",
            "configContract": "FlareSolverrSettings",
            "fields": [
                {"name": "host", "value": url},
                {"name": "requestTimeout", "value": 60},
            ],
            "tags": [tag_id],
        }
        try:
            self._call("POST", "indexerProxy", body, timeout=_FLARESOLVERR_TIMEOUT)
        except _Refused as error:
            text = str(error)
            reason = (
                "HTTP 400" if text == _UNCLEAR else text.replace(self._api_key, "***")
            )
            raise SetupError(
                f"Prowlarr не прийняв FlareSolverr: {reason}. {_FLARESOLVERR_ADVICE}"
            ) from None

    def set_login(self, username: str, password: str) -> bool:
        config = self._call("GET", "config/host")
        if config.get("authenticationMethod") != "none":
            return False
        config.update(
            authenticationMethod="forms",
            authenticationRequired="enabled",
            username=username,
            password=password,
            passwordConfirmation=password,
        )
        try:
            self._call("PUT", f"config/host/{config['id']}", config)
        except _Refused as error:
            raise SetupError(f"Prowlarr не прийняв вхід: {error}") from None
        return True

    def _indexer_schemas(self) -> list[dict[str, Any]]:
        if self._schemas is None:
            self._schemas = self._call("GET", "indexer/schema")
        return self._schemas

    def _existing(self) -> list[dict[str, Any]]:
        existing: list[dict[str, Any]] = self._call("GET", "indexer")
        return existing

    def _schema(self, name: str) -> dict[str, Any] | None:
        return next((s for s in self._indexer_schemas() if s["name"] == name), None)

    def public_indexers(self) -> list[IndexerOffer]:
        existing = {i["definitionName"] for i in self._existing()}
        offers = [
            IndexerOffer(s["name"], s["definitionName"] in existing)
            for s in self._indexer_schemas()
            if s.get("privacy") == "public"
        ]
        return sorted(offers, key=lambda offer: offer.name.lower())

    def offer(self, name: str) -> IndexerOffer | None:
        template = self._schema(name)
        if template is None:
            return None
        existing = {i["definitionName"] for i in self._existing()}
        return IndexerOffer(name, template["definitionName"] in existing)

    def has_indexers(self) -> bool:
        return bool(self._existing())

    def add_indexer(
        self,
        name: str,
        tag: int,
        *,
        username: str | None = None,
        password: str | None = None,
    ) -> str | None:
        template = self._schema(name)
        if template is None:
            return f"{name} нема у схемах Prowlarr"
        body = copy.deepcopy(template)
        body.update(enable=True, appProfileId=_APP_PROFILE, tags=[tag])
        for field in body["fields"]:
            if field["name"] == "username" and username is not None:
                field["value"] = username
            elif field["name"] == "password" and password is not None:
                field["value"] = password
        try:
            self._call("POST", "indexer", body)
        except _Refused as error:
            return str(error)
        return None

    def remove_indexer(self, name: str) -> None:
        template = self._schema(name)
        if template is None:
            return
        for indexer in self._existing():
            if indexer["definitionName"] == template["definitionName"]:
                self._call("DELETE", f"indexer/{indexer['id']}")


def _reason(error: urllib.error.HTTPError) -> str:
    """`[{"errorMessage": …}]` або `{"message": …}` з тіла 400; без розбору — загальна фраза."""
    try:
        answer = json.load(error)
    except OSError, ValueError:
        return _UNCLEAR
    items = answer if isinstance(answer, list) else [answer]
    messages = [
        str(item.get("errorMessage") or item.get("message") or "")
        for item in items
        if isinstance(item, dict)
    ]
    return "; ".join(m for m in messages if m) or _UNCLEAR
