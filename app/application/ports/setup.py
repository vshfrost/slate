"""Порти майстра `slate setup`: розмова з людиною, файл налаштувань, мережа, теки, фаєрвол."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class LanAddress:
    address: str
    prefix: int
    # Адреса видана на строк (DHCP): після перезапуску роутера може змінитися.
    dynamic: bool


@dataclass(frozen=True, slots=True)
class FirewallRule:
    """Дозволити TCP-порт для локальної мережі `source` (CIDR)."""

    source: str
    port: int


class Prompter(Protocol):
    """Розмова з людиною. `key` — стабільний ідентифікатор питання (для відповідей з файлу)."""

    def say(self, text: str) -> None: ...

    def ask(self, key: str, text: str, default: str | None = None) -> str: ...

    def ask_secret(self, key: str, text: str) -> str:
        """Ввід без відлуння; значення ніколи не виводиться назад."""
        ...

    def confirm(self, key: str, text: str, *, default: bool = True) -> bool: ...


class SettingsFile(Protocol):
    def read(self) -> Mapping[str, str]: ...

    def update(self, values: Mapping[str, str]) -> None:
        """Записує лише ці ключі; решта рядків файлу лишається як була."""
        ...


class Network(Protocol):
    def lan_addresses(self) -> list[LanAddress]: ...


class Folders(Protocol):
    def ensure(self, path: str, *, owner: str, group: str, mode: int) -> None: ...


class Firewall(Protocol):
    def has_rule(self, rule: FirewallRule) -> bool: ...

    def allow(self, rule: FirewallRule) -> None: ...
