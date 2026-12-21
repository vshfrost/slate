"""Порт черги задач: постановка, захоплення воркером, підсумок, відновлення після збою."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from types import TracebackType
from typing import Protocol, Self

from domain.jobs.ids import JobId

type JsonValue = (
    str | int | float | bool | Sequence["JsonValue"] | Mapping[str, "JsonValue"] | None
)


class JobAbandoned(Exception):
    """Збій, після якого задачу не повторюють: вона одразу провалена."""


class JobState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass(frozen=True, slots=True, kw_only=True)
class Job:
    id: JobId
    kind: str
    payload: Mapping[str, JsonValue]
    attempts: int  # включно з поточною


class JobQueue(Protocol):
    async def enqueue(
        self,
        kind: str,
        payload: Mapping[str, JsonValue],
        *,
        unique_key: str | None = None,
        run_at: datetime | None = None,
    ) -> JobId | None:
        """Ставить задачу. Ключ уже зайнятий (задачею в будь-якому стані) → `None`."""
        ...

    async def newest(self, kind: str) -> Mapping[str, JsonValue] | None:
        """Дані останньої поставленої задачі виду (у будь-якому стані); `None` — таких не було."""
        ...

    async def claim(self, worker: str) -> Job | None:
        """Бере найстарішу готову задачу; одну задачу не візьмуть двоє."""
        ...

    async def complete(self, job_id: JobId, *, attempt: int) -> None:
        """Підсумок спроби `attempt`; якщо задачу вже взяла нова спроба, нічого не змінює."""
        ...

    async def fail(
        self, job_id: JobId, error: str, *, attempt: int, retry_at: datetime | None
    ) -> None:
        """`retry_at` — коли повторити; `None` — задача остаточно `failed`. Чужу спробу не чіпає."""
        ...

    async def keep_alive(self, job_id: JobId, *, attempt: int) -> None:
        """Спроба `attempt` ще працює: захоплення рахується заново від цієї миті.

        Збою не кидає: наступне поновлення спробує знову.
        """
        ...

    async def requeue(self, job_id: JobId, *, attempt: int) -> None:
        """Перервану зупинкою спробу `attempt` повертає в чергу; вона не рахується."""
        ...

    async def release_abandoned(
        self,
        *,
        older_than: timedelta,
        max_attempts: int,
        keep: Collection[JobId] = (),
    ) -> int:
        """Задачі, захоплені давніше за `older_than`: назад у чергу, а за вичерпаних спроб — `failed`.

        `keep` — задачі, які виконує сам викликач: їх не чіпає.
        """
        ...


class JobSignal(Protocol):
    """Будильник воркера: нова задача будить `wait` без очікування опитування."""

    async def __aenter__(self) -> Self: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None: ...

    async def wait(self, max_wait: timedelta) -> bool:
        """`True` — розбудила нова задача, `False` — минув `max_wait`."""
        ...
