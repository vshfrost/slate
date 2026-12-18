"""Кроки `slate install`: що ставиться, в якому порядку, на яких портах."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.install.artifacts import PINNED, Artifact
from application.install.services import ChatChannel
from application.ports.host import Host


@dataclass(frozen=True)
class Port:
    number: int
    service: str
    # Імена процесів, яким цей порт належить; інший процес на порту — чужий.
    owners: tuple[str, ...]


@dataclass(frozen=True)
class StepContext:
    host: Host
    channel: ChatChannel | None
    artifacts: Mapping[str, Artifact]
    new_password: Callable[[], str]


@dataclass(frozen=True)
class Step:
    key: str
    title: str
    ports: tuple[Port, ...]
    # `None` — крок виконується щоразу (він сам безпечний до повтору).
    is_done: Callable[[Host], bool] | None
    run: Callable[[StepContext], None]


def build_steps(artifacts: Mapping[str, Artifact] = PINNED) -> tuple[Step, ...]:
    raise NotImplementedError
