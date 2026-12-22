"""Захист API, відкритого в домашню мережу без входу (docs/setup.md, «API у локальній мережі»).

Два правила, обидва відповідають кодом 403 у тілі помилок slate:
- `Host` має бути одним із відомих імен сервера: цього досить, щоб сторінка чужого сайту не дістала API через
  підміну DNS (її запит іде з її власним іменем);
- запит, що щось змінює (не GET/HEAD/OPTIONS), із заголовком `Origin` дозволений лише з тих самих імен: чужий сайт
  в браузері людини не може керувати slate. Запит без `Origin` (notificator, плагін Jellyfin) іде далі — він
  має свій токен.
"""

from collections.abc import Collection
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from infrastructure.http.errors import error_response

_READ_ONLY = frozenset({"GET", "HEAD", "OPTIONS"})
HOST_MESSAGE = "Невідома адреса сервера"
ORIGIN_MESSAGE = "Запит із чужого сайту відхилено"


def host_name(host_header: str) -> str:
    """Ім'я чи IP з заголовка `Host` без порту й квадратних дужок, малими літерами."""
    value = host_header.strip().lower()
    if value.startswith("["):
        name = value[1:].partition("]")[0]
    else:
        name = value.partition(":")[0]
    return name.rstrip(".")


def origin_name(origin: str) -> str:
    """Ім'я з `Origin`; `null` і нерозбірливе значення дають порожній рядок (ніколи не дозволене)."""
    try:
        return (urlsplit(origin.strip()).hostname or "").rstrip(".")
    except ValueError:
        return ""


class LanGuard:
    def __init__(self, app: ASGIApp, allowed_hosts: Collection[str]) -> None:
        self._app = app
        self._allowed = frozenset(name.lower() for name in allowed_hosts)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        if host_name(headers.get("host", "")) not in self._allowed:
            await self._refuse(scope, receive, send, "host_not_allowed", HOST_MESSAGE)
            return
        origin = headers.get("origin")
        if (
            origin is not None
            and scope["method"] not in _READ_ONLY
            and origin_name(origin) not in self._allowed
        ):
            await self._refuse(
                scope, receive, send, "origin_not_allowed", ORIGIN_MESSAGE
            )
            return
        await self._app(scope, receive, send)

    @staticmethod
    async def _refuse(
        scope: Scope, receive: Receive, send: Send, code: str, message: str
    ) -> None:
        response = error_response(Request(scope), 403, code, message)
        await response(scope, receive, send)
