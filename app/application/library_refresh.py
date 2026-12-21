"""Оновлення бібліотек, яке не вдалося одразу, повторює черга задач."""

from collections.abc import Mapping
from dataclasses import dataclass

from application.ports.job_queue import JsonValue
from application.ports.library import MediaServer

LIBRARY_REFRESH_JOB = "library_refresh"


@dataclass(frozen=True, kw_only=True)
class RefreshLibraries:
    media_server: MediaServer

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        raise NotImplementedError
