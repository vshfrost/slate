"""Розмова з людиною: консоль і відповіді з файлу (для тестів)."""

from collections.abc import Callable, Mapping, Sequence

from application.ports.setup import ChecklistResult, ChecklistRow
from application.setup.wizard import SetupError
from infrastructure.setup.keys import ESCAPE

_YES = {"y", "yes"}
_NO = {"n", "no"}
_HINT = "Y/n, Esc — ні"
_EXPLAIN = "Відповідайте y (чи Enter) — так, n (чи Esc) — ні."


class ConsolePrompter:
    def __init__(
        self,
        *,
        read: Callable[[str], str],
        read_secret: Callable[[str], str],
        write: Callable[[str], None],
        read_yes_no: Callable[[str], str] | None = None,
        read_checklist: Callable[
            [str, Sequence[ChecklistRow], Sequence[str]], ChecklistResult | None
        ]
        | None = None,
    ) -> None:
        self._read_checklist = read_checklist
        self._read = read
        self._read_yes_no = read_yes_no or read
        self._read_secret = read_secret
        self._write = write

    def say(self, text: str) -> None:
        self._write(text)

    def ask(self, key: str, text: str, default: str | None = None) -> str:
        suffix = f" [{default}]" if default else ""
        return self._read(f"{text}{suffix}: ").strip() or (default or "")

    def ask_secret(self, key: str, text: str) -> str:
        # Ввід без відлуння; прочитане значення нікуди не виводиться.
        return self._read_secret(f"{text} (ввід прихований): ")

    def checklist(
        self,
        key: str,
        heading: str,
        rows: Sequence[ChecklistRow],
        actions: Sequence[str] = (),
    ) -> ChecklistResult | None:
        if self._read_checklist is None:
            return None
        return self._read_checklist(heading, rows, actions)

    def has_answer(self, key: str) -> bool:
        return False

    def confirm(self, key: str, text: str, *, default: bool = True) -> bool:
        # Усі питання «так/ні» однакові: Enter — так, Esc — ні; `default` стосується лише автоматичної установки.
        while True:
            answer = self._read_yes_no(f"{text} [{_HINT}]: ")
            if answer == ESCAPE:
                return False
            answer = answer.strip().lower()
            if not answer or answer in _YES:
                return True
            if answer in _NO:
                return False
            self._write(_EXPLAIN)


class ScriptedPrompter:
    """Відповіді за ключем питання; кожне питання — один раз.

    Питання без відповіді бере типове значення; якщо його нема — помилка з назвою питання.
    Те саме питання вдруге (відповідь не підійшла) — теж помилка, щоб не крутитися без кінця;
    список відповідей дає по одній на кожну спробу.
    """

    def __init__(
        self,
        answers: Mapping[str, str | bool | list[str]],
        write: Callable[[str], None],
    ) -> None:
        self._answers = answers
        self._write = write
        self._asked: set[str] = set()
        self._tries: dict[str, int] = {}

    def say(self, text: str) -> None:
        self._write(text)

    def has_answer(self, key: str) -> bool:
        return key in self._answers

    def _take(self, key: str) -> str | bool | None:
        answer = self._answers.get(key)
        if isinstance(answer, list):
            # Список — по відповіді на кожну спробу того самого питання (хибна, потім дійсна).
            tried = self._tries.get(key, 0)
            if tried >= len(answer):
                raise SetupError(f"Відповідь на питання {key} не підійшла")
            self._tries[key] = tried + 1
            return answer[tried]
        if key in self._asked:
            raise SetupError(f"Відповідь на питання {key} не підійшла")
        self._asked.add(key)
        return answer

    def checklist(
        self,
        key: str,
        heading: str,
        rows: Sequence[ChecklistRow],
        actions: Sequence[str] = (),
    ) -> ChecklistResult | None:
        return None  # відповіді з файлу йдуть рядками, як і раніше

    def ask(self, key: str, text: str, default: str | None = None) -> str:
        answer = self._take(key)
        if answer is None:
            if default is None:
                raise SetupError(f"Немає відповіді на питання {key}")
            return default
        return str(answer)

    def ask_secret(self, key: str, text: str) -> str:
        answer = self._take(key)
        if answer is None:
            raise SetupError(f"Немає відповіді на питання {key}")
        return str(answer)

    def confirm(self, key: str, text: str, *, default: bool = True) -> bool:
        answer = self._take(key)
        return default if answer is None else bool(answer)
