"""Telegram Bot API для майстра: `getMe` і пошук групи за першим повідомленням."""

import time
import urllib.request
from collections.abc import Callable
from typing import Any

from application.ports.setup import BotInfo, GroupMessage
from application.setup.wizard import SetupError


class BotApi:
    def __init__(
        self,
        *,
        urlopen: Callable[..., Any] = urllib.request.urlopen,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._urlopen = urlopen
        self._monotonic = monotonic

    def get_me(self, token: str) -> BotInfo | None:
        raise SetupError("не реалізовано")

    def wait_for_group_message(
        self, token: str, wait_seconds: float
    ) -> GroupMessage | None:
        raise SetupError("не реалізовано")
