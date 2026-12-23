"""Що з `slate.env` переходить у базу при першому оновленні."""

from application.ports.job_queue import JsonValue
from bootstrap.settings import Settings


def env_seed(settings: Settings) -> dict[str, JsonValue]:
    raise NotImplementedError
