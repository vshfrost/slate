"""Плагіни Jellyfin за API: каталог, встановлення, перезапуск, налаштування."""

import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any

from application.ports.setup import ServiceUnavailable
from application.setup.wizard import SetupError

_CLIENT = 'MediaBrowser Client="slate", Device="slate setup", DeviceId="slate-setup", Version="1"'
# GUID пакета в каталозі Jellyfin (репозиторій плагінів за замовчуванням).
_PACKAGES = {"Webhook": "71552a5a-5c5c-4350-a2ae-ebe451a30173"}
_RESTART_PAUSE = 2.0
_STARTING = 503  # Jellyfin відповідає так, поки піднімається


class JellyfinPluginsApi:
    def __init__(
        self,
        *,
        urlopen: Callable[..., Any] = urllib.request.urlopen,
        attempts: int = 3,
        restart_attempts: int = 60,
        sleep: Callable[[float], None] = time.sleep,
        timeout: float = 10.0,
    ) -> None:
        self._urlopen = urlopen
        self._attempts = attempts
        self._restart_attempts = restart_attempts
        self._sleep = sleep
        self._timeout = timeout

    def plugin_id(self, url: str, key: str, name: str) -> str | None:
        answer = json.loads(self._call("GET", url, "/Plugins", key) or b"[]")
        if not isinstance(answer, list):
            raise ServiceUnavailable("Jellyfin віддав список плагінів не списком")
        for plugin in answer:
            if plugin.get("Name") == name and plugin.get("Id"):
                return str(plugin["Id"])
        return None

    def install(self, url: str, key: str, name: str) -> None:
        guid = _PACKAGES.get(name)
        if guid is None:
            raise SetupError(f"Плагін {name} не вдалося поставити: невідомий пакет")
        self._call(
            "POST",
            url,
            f"/Packages/Installed/{urllib.parse.quote(name)}",
            key,
            query={"assemblyGuid": guid},
            rejected=f"Плагін {name} не вдалося поставити: каталог Jellyfin відхилив запит",
        )

    def restart(self, url: str, key: str) -> None:
        self._call("POST", url, "/System/Restart", key)
        for _ in range(self._restart_attempts):
            # Jellyfin ще кілька секунд відповідає, поки зупиняється: спершу пауза.
            self._sleep(_RESTART_PAUSE)
            try:
                self._call(
                    "GET", url, "/System/Info/Public", key, attempts=1, starting=True
                )
            except ServiceUnavailable:
                continue
            return
        raise ServiceUnavailable(
            "Jellyfin ще не запустився після перезапуску. Перевір: systemctl status jellyfin"
        )

    def configuration(self, url: str, key: str, plugin_id: str) -> dict[str, Any]:
        answer = json.loads(
            self._call("GET", url, f"/Plugins/{plugin_id}/Configuration", key) or b"{}"
        )
        if not isinstance(answer, dict):
            raise ServiceUnavailable("Jellyfin віддав налаштування плагіна не об'єктом")
        return answer

    def set_configuration(
        self, url: str, key: str, plugin_id: str, configuration: dict[str, Any]
    ) -> None:
        self._call(
            "POST",
            url,
            f"/Plugins/{plugin_id}/Configuration",
            key,
            body=configuration,
            rejected="Jellyfin відхилив налаштування плагіна",
        )

    def _call(  # noqa: PLR0913 — частини одного HTTP-запиту
        self,
        method: str,
        url: str,
        path: str,
        key: str,
        *,
        query: Mapping[str, str] | None = None,
        body: Mapping[str, Any] | None = None,
        rejected: str | None = None,
        attempts: int | None = None,
        starting: bool = False,
    ) -> bytes:
        """Лише помилки з'єднання повторюються: сервіс міг щойно стартувати. Ключ — лише в заголовку.

        `starting`: HTTP 503 — Jellyfin ще піднімається, як і відхилене з'єднання; інші відмови зупиняють крок.
        """
        base = url.rstrip("/")
        address = base + path
        if query:
            address += f"?{urllib.parse.urlencode(query)}"
        tries = attempts or self._attempts
        for attempt in range(tries):
            request = urllib.request.Request(  # noqa: S310 — адреса з налаштувань
                address,
                data=json.dumps(body).encode() if body is not None else None,
                method=method,
                headers={
                    "Authorization": f'{_CLIENT}, Token="{key}"',
                    "Content-Type": "application/json",
                },
            )
            try:
                with self._urlopen(request, timeout=self._timeout) as answer:
                    return bytes(answer.read())
            except urllib.error.HTTPError as error:
                with error:
                    code = error.code
                if starting and code == _STARTING:
                    if attempt + 1 < tries:
                        self._sleep(1.0)
                    continue
                raise SetupError(
                    f"{rejected or 'Jellyfin відхилив запит'} (HTTP {code}, {path})"
                ) from None
            except OSError, http.client.HTTPException:
                if attempt + 1 < tries:
                    self._sleep(1.0)
        raise ServiceUnavailable(
            f"Jellyfin не відповідає за адресою {base}. Перевір: systemctl status jellyfin"
        )
