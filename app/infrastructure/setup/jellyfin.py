"""Jellyfin за API: стартовий майстер, вхід адміна, бібліотеки, ключ API."""

import http.client
import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Collection, Mapping
from http import HTTPStatus
from typing import Any

from application.ports.setup import LibrarySpec
from application.setup.wizard import SetupError

_CLIENT = 'MediaBrowser Client="slate", Device="slate setup", DeviceId="slate-setup", Version="1"'
_REJECTED = (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN)
_ABSENT = (HTTPStatus.NOT_FOUND, HTTPStatus.METHOD_NOT_ALLOWED)


class JellyfinApi:
    def __init__(
        self,
        *,
        urlopen: Callable[..., Any] = urllib.request.urlopen,
        timeout: float = 10.0,
    ) -> None:
        self._urlopen = urlopen
        self._timeout = timeout

    def startup_completed(self, url: str) -> bool:
        answer = self._json(self._call("GET", url, "/System/Info/Public"))
        return bool(answer.get("StartupWizardCompleted"))

    def complete_startup(
        self, url: str, *, language: str, country: str, admin: str, password: str
    ) -> None:
        self._call(
            "POST",
            url,
            "/Startup/Configuration",
            body={
                "UICulture": language,
                "MetadataCountryCode": country,
                "PreferredMetadataLanguage": language,
            },
        )
        # Без цього GET Jellyfin не створює запис першого користувача для наступного POST.
        self._call("GET", url, "/Startup/User")
        self._call(
            "POST", url, "/Startup/User", body={"Name": admin, "Password": password}
        )
        self._call(
            "POST",
            url,
            "/Startup/RemoteAccess",
            body={"EnableRemoteAccess": False, "EnableAutomaticPortMapping": False},
        )
        self._call("POST", url, "/Startup/Complete")

    def sign_in(self, url: str, admin: str, password: str) -> str | None:
        answer = self._call(
            "POST",
            url,
            "/Users/AuthenticateByName",
            body={"Username": admin, "Pw": password},
            rejected_ok=True,
        )
        if answer is None:
            return None
        token = self._json(answer).get("AccessToken")
        if not isinstance(token, str) or not token:
            raise SetupError(_unexpected("вхід адміна"))
        return token

    def library_names(self, url: str, token: str) -> set[str]:
        folders = json.loads(
            self._call("GET", url, "/Library/VirtualFolders", token=token) or b"[]"
        )
        return {str(folder["Name"]) for folder in folders}

    def add_library(self, url: str, token: str, library: LibrarySpec) -> None:
        self._call(
            "POST",
            url,
            "/Library/VirtualFolders",
            query={
                "name": library.name,
                "collectionType": library.kind,
                "refreshLibrary": "false",
            },
            body={"LibraryOptions": {"PathInfos": [{"Path": library.path}]}},
            token=token,
        )

    def api_key(self, url: str, token: str, app: str) -> str:
        key = self._find_key(url, token, app)
        if key is None:
            self._call("POST", url, "/Auth/Keys", query={"app": app}, token=token)
            key = self._find_key(url, token, app)
        if key is None:
            raise SetupError(_unexpected("створення ключа API"))
        return key

    def user_names(self, url: str, token: str) -> set[str]:
        return {name for name, _ in self._users(url, token)}

    def create_user(self, url: str, token: str, name: str, password: str) -> None:
        # Новий користувач Jellyfin не адмін і бачить усі бібліотеки (EnableAllFolders) — окремої політики не треба.
        self._call(
            "POST",
            url,
            "/Users/New",
            body={"Name": name, "Password": password},
            token=token,
        )

    def set_user_password(self, url: str, token: str, name: str, password: str) -> None:
        user_id = dict(self._users(url, token)).get(name)
        if user_id is None:
            raise SetupError(f"У Jellyfin нема користувача {name}")
        # Спершу скидання, потім новий пароль без старого: так працює і з ключем API, і зі старими версіями.
        for body in ({"ResetPassword": True}, {"CurrentPw": "", "NewPw": password}):
            answer = self._call(
                "POST",
                url,
                "/Users/Password",
                query={"userId": user_id},
                body=body,
                token=token,
                absent_ok=True,
            )
            if (
                answer is None
            ):  # старіший Jellyfin міняє пароль за `/Users/<id>/Password`
                self._call(
                    "POST",
                    url,
                    f"/Users/{urllib.parse.quote(user_id)}/Password",
                    body=body,
                    token=token,
                )

    def group_libraries(
        self, url: str, token: str, name: str, libraries: Collection[str]
    ) -> None:
        folders = json.loads(
            self._call("GET", url, "/Library/VirtualFolders", token=token) or b"[]"
        )
        try:
            ids = [
                str(folder["ItemId"])
                for folder in folders
                if folder["Name"] in libraries
            ]
            user = next(u for u in self._user_dtos(url, token) if u["Name"] == name)
            user_id = str(user["Id"])
            configuration = dict(user["Configuration"])
            grouped = list(configuration.get("GroupedFolders") or [])
        except ValueError, KeyError, TypeError, StopIteration:
            raise SetupError(_unexpected("налаштування користувача")) from None
        missing = [item for item in ids if item not in grouped]
        if not missing:
            return
        body = {**configuration, "GroupedFolders": [*grouped, *missing]}
        answer = self._call(
            "POST",
            url,
            "/Users/Configuration",
            query={"userId": user_id},
            body=body,
            token=token,
            absent_ok=True,
        )
        if answer is None:  # старіший Jellyfin: `/Users/<id>/Configuration`
            self._call(
                "POST",
                url,
                f"/Users/{urllib.parse.quote(user_id)}/Configuration",
                body=body,
                token=token,
            )

    def _user_dtos(self, url: str, token: str) -> list[dict[str, Any]]:
        users = json.loads(self._call("GET", url, "/Users", token=token) or b"[]")
        return [dict(user) for user in users]

    def _users(self, url: str, token: str) -> list[tuple[str, str]]:
        try:
            return [
                (str(user["Name"]), str(user["Id"]))
                for user in self._user_dtos(url, token)
            ]
        except ValueError, KeyError, TypeError:
            raise SetupError(_unexpected("список користувачів")) from None

    def _find_key(self, url: str, token: str, app: str) -> str | None:
        answer = self._json(self._call("GET", url, "/Auth/Keys", token=token))
        for item in answer.get("Items", []):
            if item.get("AppName") == app and item.get("AccessToken"):
                return str(item["AccessToken"])
        return None

    @staticmethod
    def _json(raw: bytes | None) -> Mapping[str, Any]:
        try:
            answer = json.loads(raw or b"{}")
        except ValueError:
            raise SetupError(_unexpected("відповідь")) from None
        if not isinstance(answer, dict):
            raise SetupError(_unexpected("відповідь"))
        return answer

    def _call(  # noqa: PLR0913 — частини одного HTTP-запиту
        self,
        method: str,
        url: str,
        path: str,
        *,
        query: Mapping[str, str] | None = None,
        body: Mapping[str, Any] | None = None,
        token: str | None = None,
        rejected_ok: bool = False,
        absent_ok: bool = False,
    ) -> bytes | None:
        """Тіло відповіді. 401/403 → `None`, якщо `rejected_ok`; 404/405 → `None`, якщо `absent_ok`; інакше помилка.

        Токен лише в заголовку: ні адреса, ні текст помилки його не містять.
        """
        address = f"{url.rstrip('/')}{path}"
        if query:
            address += f"?{urllib.parse.urlencode(query)}"
        authorization = f'{_CLIENT}, Token="{token}"' if token else _CLIENT
        request = urllib.request.Request(  # noqa: S310 — адреса з налаштувань
            address,
            data=json.dumps(body).encode() if body is not None else None,
            method=method,
            headers={
                "Authorization": authorization,
                "Content-Type": "application/json",
            },
        )
        try:
            with self._urlopen(request, timeout=self._timeout) as answer:
                return bytes(answer.read())
        except urllib.error.HTTPError as error:
            with error:
                if error.code in _REJECTED and rejected_ok:
                    return None
                if error.code in _ABSENT and absent_ok:
                    return None
                reason = f"HTTP {error.code}"
        except (OSError, http.client.HTTPException) as error:
            reason = type(error).__name__
        raise SetupError(
            f"Jellyfin недоступний або відхилив запит ({reason}). "
            "Перевір, що сервіс працює (systemctl status jellyfin), і повтори команду"
        )


def _unexpected(what: str) -> str:
    return f"Jellyfin відповів несподівано ({what}). Повтори: slate setup jellyfin"
