"""Порт системи сервера: користувачі, файли й systemd. Реалізує infrastructure; тести — фейк без root і systemd."""

from collections.abc import Sequence
from typing import Protocol


class Host(Protocol):
    def user_exists(self, name: str) -> bool: ...

    def create_system_user(self, name: str) -> None:
        """Системний користувач без входу й домашньої теки. Наявний користувач — помилка."""
        ...

    def read_file(self, path: str) -> str | None:
        """Вміст файлу; `None`, якщо файлу нема."""
        ...

    def write_file(self, path: str, content: str, *, mode: int) -> None:
        """Створює або замінює файл із такими правами."""
        ...

    def create_file_if_missing(self, path: str, content: str, *, mode: int) -> bool:
        """Створює файл із такими правами від початку; наявний не чіпає. `True`, якщо створив."""
        ...

    def reload_units(self) -> None: ...

    def enable_units(self, names: Sequence[str]) -> None: ...

    def disable_units(self, names: Sequence[str]) -> None: ...
