"""Воркер задач. Запуск: `python -m bootstrap.worker`."""

import asyncio
from collections.abc import Mapping

from application.jobs.processor import JobHandler
from bootstrap.settings import Settings


class Worker:
    async def run(self, stop: asyncio.Event) -> None:
        return None


def build_worker(
    settings: Settings, handlers: Mapping[str, JobHandler] | None = None
) -> Worker:
    return Worker()


def main() -> None:
    return None


if __name__ == "__main__":
    main()
