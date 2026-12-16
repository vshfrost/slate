"""GET JSON для зовнішніх сервісів пошуку.

Адреса запиту несе назву з чату, а в TMDB ще й ключ, тому ні вона, ні текст винятків urllib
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


class RequestFailed(Exception):
    """Запит не вдався. Текст без адреси й ключів."""


def get_json(
    service: str, url: str, *, headers: Mapping[str, str], timeout: float
) -> Any:
    request = urllib.request.Request(url, headers=dict(headers))  # noqa: S310 (адреса з налаштувань)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return json.loads(response.read(MAX_BODY))
    except urllib.error.HTTPError as error:
        reason = f"HTTP {error.code}"
    except (OSError, http.client.HTTPException, ValueError) as error:
        reason = type(error).__name__
    logger.warning("%s не відповідає: %s", service, reason)
    raise RequestFailed(f"{service} не відповідає: {reason}") from None
