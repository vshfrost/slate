"""GET JSON для зовнішніх сервісів пошуку.

Адреса запиту несе назву з чату чи ключ, тому ні вона, ні текст винятків urllib
не потрапляють у помилки та лог: лише статус або тип збою.
"""

import http.client
import json
import logging
import urllib.error
import urllib.request
from collections.abc import Mapping
from typing import Any

logger = logging.getLogger(__name__)

MAX_BODY = 20 * 1024 * 1024
HTTP_OK = 200


class RequestFailed(Exception):
    """Запит не вдався. Текст без адреси й ключів; `status` — код HTTP, коли сервіс відповів."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def get_json(
    service: str, url: str, *, headers: Mapping[str, str], timeout: float
) -> Any:
    request = urllib.request.Request(url, headers=dict(headers))  # noqa: S310 (адреса з налаштувань)
    return _read_json(service, request, timeout)


def _read_json(service: str, request: urllib.request.Request, timeout: float) -> Any:
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return json.loads(response.read(MAX_BODY))
    except urllib.error.HTTPError as error:
        reason, status = f"HTTP {error.code}", error.code
        error.close()
    except (OSError, http.client.HTTPException, ValueError) as error:
        reason, status = type(error).__name__, None
    logger.warning("%s не відповідає: %s", service, reason)
    raise RequestFailed(f"{service} не відповідає: {reason}", status) from None


def get_bytes(service: str, url: str, *, timeout: float) -> bytes:
    """GET без розбору: картинка. Лише https; текст помилок без адреси."""
    if not url.startswith("https://"):
        raise RequestFailed(f"{service}: адреса не https")
    request = urllib.request.Request(url)  # noqa: S310 (лише https, перевірено вище)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            body: bytes = response.read(MAX_BODY)
            return body
    except urllib.error.HTTPError as error:
        reason, status = f"HTTP {error.code}", error.code
        error.close()
    except (OSError, http.client.HTTPException) as error:
        reason, status = type(error).__name__, None
    logger.warning("%s не відповідає: %s", service, reason)
    raise RequestFailed(f"{service} не відповідає: {reason}", status) from None


def post_json(
    service: str,
    url: str,
    body: Any,
    *,
    headers: Mapping[str, str],
    timeout: float,
) -> Any:
    request = urllib.request.Request(  # noqa: S310 (адреса з налаштувань)
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    return _read_json(service, request, timeout)


class RequestTimedOut(RequestFailed):
    """Сервіс не відповів за відведений час."""


def post_for_status(  # noqa: PLR0913 — адреса, тіло й межі окремими іменованими аргументами
    service: str,
    url: str,
    body: Any,
    *,
    headers: Mapping[str, str],
    timeout: float,
    expected: tuple[int, ...] = (400,),
) -> int:
    """POST без розбору відповіді: 200 для успіху чи один із `expected` (відмова сервісу по суті).

    Тіло запиту й відповіді не читаються й не потрапляють ні в текст помилки, ні в лог: у них можуть бути паролі й ключі.
    """
    request = urllib.request.Request(  # noqa: S310 (адреса з налаштувань)
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout):  # noqa: S310
            return HTTP_OK
    except urllib.error.HTTPError as error:
        reason, status = f"HTTP {error.code}", error.code
        error.close()
        if status in expected:
            return status
    except (OSError, http.client.HTTPException) as error:
        if _timed_out(error):
            logger.warning("%s не відповів за %s с", service, timeout)
            raise RequestTimedOut(f"{service} не відповів вчасно") from None
        reason, status = type(error).__name__, None
    logger.warning("%s не відповідає: %s", service, reason)
    raise RequestFailed(f"{service} не відповідає: {reason}", status) from None


def _timed_out(error: Exception) -> bool:
    inner = error.reason if isinstance(error, urllib.error.URLError) else error
    return isinstance(inner, TimeoutError)
