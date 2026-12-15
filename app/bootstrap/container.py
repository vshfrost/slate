"""Composition root: єдине місце, де конкретні реалізації з'єднуються з портами.

Контейнер тримає налаштування й ФАБРИКИ, а не спільні stateful-обʼєкти на кшталт
сесій БД: unit of work створюється заново на кожну операцію.
"""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue
from bootstrap.settings import Settings
from infrastructure.clock import SystemClock
from infrastructure.db.engine import create_engine
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue


@dataclass(frozen=True, slots=True)
class Container:
    settings: Settings
    # Пул з'єднань — один на застосунок; закривається в lifespan (bootstrap.api).
    engine: AsyncEngine
    unit_of_work: UnitOfWorkFactory
    clock: Clock
    job_queue: JobQueue


def build_container(settings: Settings) -> Container:
    # Engine лінивий: з'єднання відкриваються при першому запиті, не тут.
    engine = create_engine(settings.database_url.get_secret_value())
    unit_of_work = unit_of_work_factory(engine)
    clock = SystemClock()
    return Container(
        settings=settings,
        engine=engine,
        unit_of_work=unit_of_work,
        clock=clock,
        job_queue=PostgresJobQueue(engine, clock),
    )
