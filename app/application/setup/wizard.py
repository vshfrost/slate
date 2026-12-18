"""Каркас майстра `slate setup`: кроки йдуть по черзі, кожен можна пройти окремо."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from application.ports.setup import Prompter, SettingsFile

Validator = Callable[[str], str | None]

HIDDEN_MARK = "(задано)"


class SetupError(Exception):
    """Крок не можна виконати; текст — для людини."""


class UnknownStep(SetupError):
    def __init__(self, name: str, available: Sequence[str]) -> None:
        super().__init__(f"Невідомий крок «{name}». Доступні: {', '.join(available)}")
        self.name = name
        self.available = tuple(available)


class StepContext:
    def __init__(
        self,
        prompter: Prompter,
        settings: SettingsFile,
        current: Mapping[str, str],
        *,
        guided: bool = False,
    ) -> None:
        self.guided = guided
        self._prompter = prompter
        self._settings = settings
        self._current = dict(current)

    @property
    def current(self) -> Mapping[str, str]:
        return self._current

    def say(self, text: str) -> None:
        self._prompter.say(text)

    def confirm(self, key: str, text: str, *, default: bool = True) -> bool:
        return self._prompter.confirm(key, text, default=default)

    def ask(
        self,
        key: str,
        text: str,
        default: str | None = None,
        validate: Validator | None = None,
    ) -> str:
        """Питає, доки значення не пройде перевірку. Типове — поточне значення з файлу."""
        proposed = self._current.get(key) or default
        while True:
            value = self._prompter.ask(key, text, proposed).strip()
            problem = validate(value) if validate else None
            if problem is None:
                return value
            self._prompter.say(problem)

    def secret(self, key: str, text: str, validate: Validator | None = None) -> str:
        """Секрет вводиться приховано; заданий уже секрет лишається за згодою й не показується.

        Перевірка (`validate`) стосується і наявного секрету, і нового: нове значення питається, доки не пройде.
        """
        current = self._current.get(key)
        if current and self._prompter.confirm(
            f"keep:{key}", f"{text} {HIDDEN_MARK}. Лишити?", default=True
        ):
            problem = validate(current) if validate else None
            if problem is None:
                return current
            self._prompter.say(problem)
        while True:
            value = self._prompter.ask_secret(key, text).strip()
            problem = validate(value) if validate else None
            if problem is None:
                return value
            self._prompter.say(problem)

    def save(self, values: Mapping[str, str]) -> None:
        self._settings.update(values)
        self._current.update(values)


@dataclass(frozen=True, slots=True)
class Step:
    name: str
    title: str
    # Ключі файлу налаштувань, які крок пише; усі задані → крок уже налаштований.
    keys: tuple[str, ...]
    run: Callable[[StepContext], None]
    secret_keys: tuple[str, ...] = ()
    # Не йде в загальному проході, лише за назвою: `slate setup <крок>`.
    manual: bool = False


class Setup:
    def __init__(
        self, steps: Sequence[Step], prompter: Prompter, settings: SettingsFile
    ) -> None:
        self._steps = list(steps)
        self._prompter = prompter
        self._settings = settings

    def names(self) -> list[str]:
        return [step.name for step in self._steps]

    def run(self, only: str | None = None) -> None:
        if only is None:
            chosen = self._steps
        else:
            chosen = [step for step in self._steps if step.name == only]
            if not chosen:
                raise UnknownStep(only, self.names())
        for step in chosen:
            self._run_step(step)

    def _run_step(self, step: Step) -> None:
        current = self._settings.read()
        self._prompter.say(f"\n== {step.title} ==")
        if step.keys and all(current.get(key) for key in step.keys):
            for key in step.keys:
                shown = HIDDEN_MARK if key in step.secret_keys else current[key]
                self._prompter.say(f"  {key}={shown}")
            if self._prompter.confirm(
                f"keep:{step.name}", "Крок уже налаштований. Лишити як є?", default=True
            ):
                return
        step.run(StepContext(self._prompter, self._settings, current))
