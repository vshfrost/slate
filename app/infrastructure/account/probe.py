"""Проба сервісу для кабінету: відповідає, не приймає ключ чи мовчить."""

import asyncio
import http.client
import logging
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping

from application.ports.account import Reach

logger = logging.getLogger(__name__)

_TIMEOUT = 3.0
_SERVER_ERROR = 500
_REJECTED = (401, 403)
_LOGIN_REFUSED = "Fails."


class HttpServiceProbe:
    """GET за `url` + `path`; з `login` — вхід у qBittorrent. Адреса, ключі й пароль у лог і текст не потрапляють."""

    def __init__(
        self,
        *,
        app: str,
        url: str,
        path: str = "",
        headers: Mapping[str, str] | None = None,
        login: tuple[str, str] | None = None,
    ) -> None:
        self.app = app
        self._base = url.rstrip("/")
        self._path = path
        self._headers = dict(headers or {})
        self._login = login

    async def reach(self) -> Reach:
        return await asyncio.to_thread(self._reach)

    def _reach(self) -> Reach:
        try:
            if self._login is None:
                self._get()
                return Reach.OK
            return self._sign_in(*self._login)
        except urllib.error.HTTPError as error:
            code = error.code
            error.close()
            if code in _REJECTED:
                return Reach.LOGIN
            return Reach.DOWN if code >= _SERVER_ERROR else Reach.OK
        except (OSError, http.client.HTTPException) as error:
            logger.warning("%s не відповідає: %s", self.app, type(error).__name__)
            return Reach.DOWN

    def _get(self) -> None:
        request = urllib.request.Request(self._base + self._path, headers=self._headers)  # noqa: S310 (адреса з налаштувань)
        with urllib.request.urlopen(request, timeout=_TIMEOUT):  # noqa: S310
            return

    def _sign_in(self, user: str, password: str) -> Reach:
        form = urllib.parse.urlencode({"username": user, "password": password})
        request = urllib.request.Request(  # noqa: S310 (адреса з налаштувань)
            f"{self._base}/api/v2/auth/login",
            data=form.encode(),
            headers={"Referer": self._base},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:  # noqa: S310
            answer = response.read(64).decode(errors="replace").strip()
        return Reach.LOGIN if answer == _LOGIN_REFUSED else Reach.OK
