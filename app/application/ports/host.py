"""Порт системи сервера: користувачі, файли й systemd. Реалізує infrastructure; тести — фейк без root і systemd."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

ArchiveKind = Literal["file", "tar.gz"]


class HostError(Exception):
    """Системна дія не вдалася. Текст іде людині: у ньому немає ні паролів, ні виводу команд."""


@dataclass(frozen=True)
class ListeningProcess:
    name: str
    pid: int


class Host(Protocol):
    def user_exists(self, name: str) -> bool: ...

    def create_system_user(self, name: str, *, home: str | None = None) -> None:
        """Системний користувач без входу; з `home` — ще й домашня тека. Наявний користувач — помилка."""
        ...

    def user_in_group(self, user: str, group: str) -> bool: ...

    def add_user_to_group(self, user: str, group: str) -> None:
        """Додає користувача до групи, не чіпаючи його інших груп. Уже член — нічого не робить."""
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

    def start_units(self, names: Sequence[str]) -> None: ...

    def restart_units(self, names: Sequence[str]) -> None: ...

    def file_exists(self, path: str) -> bool: ...

    def package_installed(self, name: str) -> bool: ...

    def install_packages(self, names: Sequence[str]) -> None: ...

    def run(self, command: Sequence[str], *, stdin: str | None = None) -> str:
        """Запускає команду й повертає її вивід. Збій — `HostError` без виводу й без `stdin` (там можуть бути паролі)."""
        ...

    def fetch(self, url: str) -> bytes: ...

    def unpack(self, data: bytes, dest: str, *, archive: ArchiveKind) -> None:
        """`file` — виконуваний файл `dest`; `tar.gz` — розпаковує в теку `dest`."""
        ...

    def port_owner(self, port: int) -> ListeningProcess | None:
        """Процес, що слухає TCP-порт; `None`, якщо порт вільний."""
        ...
