"""Розмова з людиною: консоль і відповіді з файлу (для тестів)."""

from collections.abc import Callable, Mapping


class ConsolePrompter:
    def __init__(
        self,
        *,
        read: Callable[[str], str],
        read_secret: Callable[[str], str],
        write: Callable[[str], None],
    ) -> None:
        raise NotImplementedError

    def say(self, text: str) -> None:
        raise NotImplementedError

    def ask(self, key: str, text: str, default: str | None = None) -> str:
        raise NotImplementedError

    def ask_secret(self, key: str, text: str) -> str:
        raise NotImplementedError

    def confirm(self, key: str, text: str, *, default: bool = True) -> bool:
        raise NotImplementedError


class ScriptedPrompter:
    """Відповіді за ключем питання; кожне питання — один раз."""

    def __init__(
        self, answers: Mapping[str, str | bool], write: Callable[[str], None]
    ) -> None:
        raise NotImplementedError

    def say(self, text: str) -> None:
        raise NotImplementedError

    def ask(self, key: str, text: str, default: str | None = None) -> str:
        raise NotImplementedError

    def ask_secret(self, key: str, text: str) -> str:
        raise NotImplementedError

    def confirm(self, key: str, text: str, *, default: bool = True) -> bool:
        raise NotImplementedError
