"""Каркас майстра `slate setup`: кроки йдуть по черзі, кожен можна пройти окремо."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from application.ports.setup import Prompter, SettingsFile

Validator = Callable[[str], str | None]


class SetupError(Exception):
    """Крок не можна виконати; текст — для людини."""


class UnknownStep(SetupError):
    def __init__(self, name: str, available: Sequence[str]) -> None:
        super().__init__(name, available)
        self.name = name
        self.available = tuple(available)


class StepContext:
    def __init__(
        self, prompter: Prompter, settings: SettingsFile, current: Mapping[str, str]
    ) -> None:
        raise NotImplementedError

    @property
    def current(self) -> Mapping[str, str]:
        raise NotImplementedError

    def say(self, text: str) -> None:
        raise NotImplementedError

    def confirm(self, key: str, text: str, *, default: bool = True) -> bool:
        raise NotImplementedError

    def ask(
        self,
        key: str,
        text: str,
        default: str | None = None,
        validate: Validator | None = None,
    ) -> str:
        raise NotImplementedError

    def secret(self, key: str, text: str) -> str:
        raise NotImplementedError

    def save(self, values: Mapping[str, str]) -> None:
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class Step:
    name: str
    title: str
    # Ключі файлу налаштувань, які крок пише; усі задані → крок уже налаштований.
    keys: tuple[str, ...]
    run: Callable[[StepContext], None]
    secret_keys: tuple[str, ...] = ()


class Setup:
    def __init__(
        self, steps: Sequence[Step], prompter: Prompter, settings: SettingsFile
    ) -> None:
        raise NotImplementedError

    def names(self) -> list[str]:
        raise NotImplementedError

    def run(self, only: str | None = None) -> None:
        raise NotImplementedError
