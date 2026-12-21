"""Справжні воркери (`build_worker`) у event loop порталу — для сценаріїв паралельності й зупинки."""

import asyncio
from collections.abc import Callable, Mapping
from concurrent.futures import Future
from dataclasses import dataclass
from typing import Any

from anyio.from_thread import BlockingPortal
from pydantic import AnyHttpUrl, SecretStr
from sqlalchemy.ext.asyncio import AsyncEngine

from application.jobs.processor import JobHandler
from bootstrap.settings import Settings
from bootstrap.worker import build_worker


@dataclass
class Started:
    stop: asyncio.Event
    future: Future[None]


class Workers:
    def __init__(self, portal: BlockingPortal, engine: AsyncEngine) -> None:
        self._portal = portal
        self._engine = engine
        self.running: list[Started] = []

    def start(self, handlers: Mapping[str, JobHandler], **settings: Any) -> Started:
        values: dict[str, Any] = {
            "environment": "test",
            "database_url": SecretStr(
                self._engine.url.render_as_string(hide_password=False)
            ),
            "worker_poll_seconds": 0.2,
            # Налаштування чату обов'язкові, але воркер їх не використовує.
            "chat_token": SecretStr("chat-token-for-bdd-0001"),
            "notificator_url": AnyHttpUrl("http://notificator:8781"),
            "notificator_token": SecretStr("client-token-for-bdd-0002"),
            "chat_callback_url": AnyHttpUrl("http://app:8000/chat/action"),
        }
        worker = build_worker(Settings(**{**values, **settings}), handlers)

        async def new_event() -> asyncio.Event:
            return asyncio.Event()

        stop = self._portal.call(new_event)
        started = Started(stop, self._portal.start_task_soon(worker.run, stop))
        self.running.append(started)
        return started

    def signal_stop(self, started: Started) -> None:
        async def set_stop() -> None:
            started.stop.set()

        self._portal.call(set_stop)

    def until(self, done: Callable[[], bool], seconds: float) -> None:
        """Чекає умову, але не довше `seconds`; що вийшло, перевіряє тест."""

        async def wait() -> None:
            for _ in range(int(seconds * 20)):
                if done():
                    return
                await asyncio.sleep(0.05)

        self._portal.call(wait)

    def settle(self, seconds: float) -> None:
        self._portal.call(asyncio.sleep, seconds)

    def close(self) -> None:
        for started in self.running:
            self.signal_stop(started)
        for started in self.running:
            started.future.result(timeout=20)
