"""Один запит до Telegram Bot API. Токен стоїть в адресі, тож помилки HTTP-клієнта далі не йдуть."""

import asyncio
import http.client
import json
import logging
import secrets
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from application.ports.messenger import MessengerUnavailable

logger = logging.getLogger(__name__)

API_URL = "https://api.telegram.org"


@dataclass(frozen=True, slots=True)
class Body:
    """Тіло запиту, що не JSON: `multipart/form-data` з картинкою."""

    data: bytes
    content_type: str


async def request(
    token: str, method: str, data: bytes | Body, *, wait_seconds: float, limit: int
) -> tuple[int, dict[str, Any]]:
    """HTTP-статус і тіло відповіді; `MessengerUnavailable` — відповіді нема чи вона не JSON."""
    body = data if isinstance(data, Body) else Body(data, "application/json")
    try:
        status, payload = await asyncio.to_thread(
            _post, token, method, body, wait_seconds, limit
        )
        answer = json.loads(payload)
    except (OSError, http.client.HTTPException, ValueError) as error:
        failure = type(error).__name__
    else:
        return status, answer if isinstance(answer, dict) else {}
    # Поза `except`: у контексті винятка лишилась би адреса з токеном.
    logger.warning("Telegram %s не відповів: %s", method, failure)
    raise MessengerUnavailable("Telegram недоступний")


def _post(
    token: str, method: str, body: Body, timeout: float, limit: int
) -> tuple[int, bytes]:
    post = urllib.request.Request(  # noqa: S310 (адреса стала: https)
        f"{API_URL}/bot{token}/{method}",
        data=body.data,
        method="POST",
        headers={"Content-Type": body.content_type},
    )
    try:
        with urllib.request.urlopen(post, timeout=timeout) as response:  # noqa: S310
            return 200, response.read(limit)
    except urllib.error.HTTPError as error:
        with error:
            return error.code, error.read(limit)


def multipart(
    fields: Mapping[str, str], files: Mapping[str, tuple[str, bytes]]
) -> Body:
    """Тіло `multipart/form-data`; файли — `{поле: (імʼя файлу, вміст)}`."""
    boundary = secrets.token_hex(16)
    parts: list[bytes] = []
    for name, value in fields.items():
        head = f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
        parts.append(f"--{boundary}\r\n{head}".encode() + value.encode() + b"\r\n")
    for name, (filename, content) in files.items():
        head = (
            f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        )
        parts.append(f"--{boundary}\r\n{head}".encode() + content + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return Body(b"".join(parts), f"multipart/form-data; boundary={boundary}")


async def download(url: str, *, wait_seconds: float, limit: int) -> bytes | None:
    """Файл за адресою http(s); `None` — не вдалося забрати чи він більший за `limit`."""
    if not url.startswith(("https://", "http://")):
        return None
    try:
        content = await asyncio.to_thread(_get, url, wait_seconds, limit)
    except OSError, http.client.HTTPException, ValueError:
        # Не `exception`: адреса постера може нести ключ доступу.
        logger.warning("Не вдалося забрати картинку")
        return None
    return content if len(content) <= limit else None


def _get(url: str, timeout: float, limit: int) -> bytes:
    get = urllib.request.Request(url)  # noqa: S310 (лише http і https)
    try:
        with urllib.request.urlopen(get, timeout=timeout) as response:  # noqa: S310
            return bytes(response.read(limit + 1))
    except urllib.error.HTTPError as error:
        error.close()
        raise
