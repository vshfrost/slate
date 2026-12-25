"""Каркас майстра `slate setup`: кроки йдуть по черзі, кожен можна пройти окремо."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from application.ports.setup import (
    ChecklistResult,
    ChecklistRow,
    DatabaseSettings,
    Prompter,
    SettingsFile,
)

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
        database: DatabaseSettings | None = None,
    ) -> None:
        self.guided = guided
        self._prompter = prompter
        self._settings = settings
        self._database = database
        self._current = dict(current)

    @property
    def current(self) -> Mapping[str, str]:
        return self._current

    def say(self, text: str) -> None:
        self._prompter.say(text)

    def confirm(self, key: str, text: str, *, default: bool = True) -> bool:
        return self._prompter.confirm(key, text, default=default)

    def checklist(
        self,
        key: str,
        heading: str,
        rows: Sequence[ChecklistRow],
        actions: Sequence[str] = (),
    ) -> ChecklistResult | None:
        return self._prompter.checklist(key, heading, rows, actions)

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

    def _automatic(self, key: str) -> bool:
        """Загальний прохід сам вибирає значення; лише заздалегідь задана відповідь (`--answers`) важливіша."""
        return self.guided and not self._prompter.has_answer(key)

    def decide(
        self,
        key: str,
        text: str,
        automatic: str,
        validate: Validator | None = None,
    ) -> str:
        """Технічне значення без питання: уже задане лишається, інакше `automatic`.

        Окремий крок (`slate setup <крок>`) питає, як і раніше.
        """
        if self._automatic(key):
            return self._current.get(key) or automatic
        return self.ask(key, text, automatic, validate)

    def agree(self, key: str, text: str, *, automatic: bool) -> bool:
        """Так чи ні без питання (`automatic`); окремий крок питає."""
        if self._automatic(key):
            return automatic
        return self.confirm(key, text, default=automatic)

    def secret_or_generate(
        self,
        key: str,
        text: str,
        generate: Callable[[], str],
        validate: Validator | None = None,
    ) -> str:
        """Секрет без питання: заданий лишається, інакше `generate()`; окремий крок питає."""
        if self._automatic(key) and not self._prompter.has_answer(f"keep:{key}"):
            return self._current.get(key) or generate()
        return self.secret(key, text, validate)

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
        """Ключі, що живуть у базі, йдуть у базу, решта — у файл налаштувань."""
        own = {} if self._database is None else self._database.keys
        in_database = {key: value for key, value in values.items() if key in own}
        in_file = {key: value for key, value in values.items() if key not in own}
        if self._database is not None and in_database:
            self._database.update(in_database)
        if in_file:
            self._settings.update(in_file)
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
        self,
        steps: Sequence[Step],
        prompter: Prompter,
        settings: SettingsFile,
        database: DatabaseSettings | None = None,
    ) -> None:
        self._steps = list(steps)
        self._prompter = prompter
        self._settings = settings
        self._database = database

    def names(self) -> list[str]:
        return [step.name for step in self._steps]

    def run(self, only: str | None = None) -> None:
        if only is None:
            chosen = self._steps
        else:
            chosen = [step for step in self._steps if step.name == only]
            if not chosen:
                raise UnknownStep(only, self.names())
        guided = only is None
        for step in chosen:
            if not (guided and step.manual):
                self._run_step(step, guided=guided)

    def _run_step(self, step: Step, *, guided: bool) -> None:
        current = {
            **self._settings.read(),
            **({} if self._database is None else self._database.read()),
        }
        self._prompter.say(f"\n== {step.title} ==")
        if step.keys and all(current.get(key) for key in step.keys):
            for key in step.keys:
                shown = HIDDEN_MARK if key in step.secret_keys else current[key]
                self._prompter.say(f"  {key}={shown}")
            # Загальний прохід уже налаштований крок не чіпає й не питає; переналаштувати — `slate setup <крок>`.
            if guided and not self._prompter.has_answer(f"keep:{step.name}"):
                return
            if self._prompter.confirm(
                f"keep:{step.name}", "Крок уже налаштований. Лишити як є?", default=True
            ):
                return
        step.run(
            StepContext(
                self._prompter,
                self._settings,
                current,
                guided=guided,
                database=self._database,
            )
        )
