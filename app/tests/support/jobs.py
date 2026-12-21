"""Допоміжне для BDD черги: читання стану задач прямо з бази та обробники-фейки."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.ports.job_queue import JsonValue


@dataclass(frozen=True, slots=True)
class JobSnapshot:
    kind: str
    state: str
    attempts: int
    run_at: datetime
    last_error: str | None
    locked_by: str | None


async def snapshots(engine: AsyncEngine) -> list[JobSnapshot]:
    async with engine.connect() as conn:
        rows = await conn.execute(
            text(
                "SELECT kind, state, attempts, run_at, last_error, locked_by "
                "FROM jobs ORDER BY created_at, kind, unique_key"
            )
        )
        return [JobSnapshot(*row) for row in rows]


class Handlers:
    """Обробники задач, що запам'ятовують виклики; `failures` — скільки перших викликів кидають помилку."""

    def __init__(self) -> None:
        self.calls: list[Mapping[str, JsonValue]] = []
        self.failures = 0
        self.always_fail = False

    async def handle(self, payload: Mapping[str, JsonValue]) -> None:
        self.calls.append(payload)
        if self.always_fail or len(self.calls) <= self.failures:
            raise RuntimeError("зовнішній сервіс недоступний")


class Gated:
    """Обробники, які стоять, доки тест не відпустить; пам'ятають, хто почав і хто скінчив."""

    def __init__(self) -> None:
        self.started: list[str] = []
        self.finished: list[str] = []
        self.gate = asyncio.Event()

    def held(self, kind: str) -> Callable[[Mapping[str, JsonValue]], Awaitable[None]]:
        async def handle(payload: Mapping[str, JsonValue]) -> None:
            self.started.append(kind)
            await self.gate.wait()
            self.finished.append(kind)

        return handle

    def quick(self, kind: str) -> Callable[[Mapping[str, JsonValue]], Awaitable[None]]:
        async def handle(payload: Mapping[str, JsonValue]) -> None:
            self.started.append(kind)
            self.finished.append(kind)

        return handle

    def broken(self, kind: str) -> Callable[[Mapping[str, JsonValue]], Awaitable[None]]:
        async def handle(payload: Mapping[str, JsonValue]) -> None:
            self.started.append(kind)
            raise RuntimeError("зовнішній сервіс недоступний")

        return handle

    def brief(
        self, kind: str, seconds: float
    ) -> Callable[[Mapping[str, JsonValue]], Awaitable[None]]:
        async def handle(payload: Mapping[str, JsonValue]) -> None:
            self.started.append(kind)
            await asyncio.sleep(seconds)
            self.finished.append(kind)

        return handle
