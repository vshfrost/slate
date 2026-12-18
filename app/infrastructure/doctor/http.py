"""Запит для `slate doctor`: статус і тіло без винятків HTTP; збій з'єднання — `ProbeFailed` без адреси й тексту винятку."""

import http.client
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from email.message import Message
from typing import Any

from application.ports.doctor import ProbeFailed

BODY_LIMIT = 5 * 1024 * 1024
TIMEOUT = 5.0


@dataclass(frozen=True, slots=True)
class Answer:
    status: int
    body: bytes
    headers: Message


def call(
    urlopen: Callable[..., Any],
    request: urllib.request.Request,
    *,
    timeout: float = TIMEOUT,
) -> Answer:
    """Адреса й ключі можуть стояти в запиті (токен Telegram), тому в помилку йде лише тип збою."""
    try:
        with urlopen(request, timeout=timeout) as response:
            return Answer(
                int(getattr(response, "status", 200)),
                bytes(response.read(BODY_LIMIT)),
                response.headers,
            )
    except urllib.error.HTTPError as error:
        with error:
            return Answer(error.code, error.read(BODY_LIMIT), error.headers)
    except (OSError, http.client.HTTPException) as error:
        raise ProbeFailed(f"помилка з'єднання ({type(error).__name__})") from None
