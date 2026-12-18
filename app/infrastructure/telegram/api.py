"""Один запит до Telegram Bot API. Токен стоїть в адресі, тож помилки HTTP-клієнта далі не йдуть."""

import asyncio
import http.client
import json
import logging
import urllib.error
import urllib.request
from typing import Any

from application.ports.messenger import MessengerUnavailable

logger = logging.getLogger(__name__)

API_URL = "https://api.telegram.org"


async def request(
    token: str, method: str, data: bytes, *, wait_seconds: float, limit: int
) -> tuple[int, dict[str, Any]]:
    """HTTP-статус і тіло відповіді; `MessengerUnavailable` — відповіді нема чи вона не JSON."""
    try:
        status, payload = await asyncio.to_thread(
            _post, token, method, data, wait_seconds, limit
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
    token: str, method: str, data: bytes, timeout: float, limit: int
) -> tuple[int, bytes]:
    post = urllib.request.Request(  # noqa: S310 (адреса стала: https)
        f"{API_URL}/bot{token}/{method}",
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(post, timeout=timeout) as response:  # noqa: S310
            return 200, response.read(limit)
    except urllib.error.HTTPError as error:
        with error:
            return error.code, error.read(limit)
