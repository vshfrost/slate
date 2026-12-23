"""Налаштування майстра `slate setup`, що живуть у базі (docs/setup.md#налаштування-в-базі)."""

from collections.abc import Callable, Mapping


class DatabaseSettingsStore:
    """`env` читає `slate.env` при кожному виклику: з нього береться адреса бази."""

    keys: frozenset[str]

    def __init__(self, env: Callable[[], Mapping[str, str]]) -> None:
        self._env = env

    def read(self) -> Mapping[str, str]:
        raise NotImplementedError

    def update(self, values: Mapping[str, str]) -> None:
        raise NotImplementedError
