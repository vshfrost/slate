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


class TmdbKeys(Protocol):
    def is_valid(self, key: str) -> bool:
        """TMDB відхилив ключ → `False`. TMDB недоступний → `SetupError`."""
        ...


@dataclass(frozen=True, slots=True)
class BotInfo:
    username: str
    # Без privacy mode бот бачить усі повідомлення групи, а не лише команди й згадки.
    sees_group_messages: bool


@dataclass(frozen=True, slots=True)
class GroupMessage:
    """Перше повідомлення від людини в групі, яке побачив бот."""

    chat_id: str
    author_id: str
    author_name: str


class TelegramBots(Protocol):
    def get_me(self, token: str) -> BotInfo | None:
        """Токен хибний → `None`. Telegram недоступний → `SetupError`."""
        ...

    def wait_for_group_message(
        self, token: str, wait_seconds: float
    ) -> GroupMessage | None:
        """Чекає нове повідомлення людини в групі; за `wait_seconds` нічого → `None`.

        Повідомлення, що були до першого виклику, пропускаються.
        """
        ...


@dataclass(frozen=True, slots=True)
class LibrarySpec:
    """Бібліотека Jellyfin: назва, тип (`movies` / `tvshows`) і одна тека."""

    name: str
    kind: str
    path: str


class JellyfinServers(Protocol):
    """Jellyfin за API. Адреса — `url` сервера; недоступний → `SetupError`."""

    def startup_completed(self, url: str) -> bool:
        """Стартовий майстер Jellyfin уже пройдено."""
        ...

    def complete_startup(
        self, url: str, *, language: str, country: str, admin: str, password: str
    ) -> None:
        """Проходить стартовий майстер: мова, адмін, віддалений доступ вимкнено."""
        ...

    def sign_in(self, url: str, admin: str, password: str) -> str | None:
        """Токен сесії адміна; логін чи пароль хибні → `None`."""
        ...

    def library_names(self, url: str, token: str) -> set[str]: ...

    def add_library(self, url: str, token: str, library: LibrarySpec) -> None: ...

    def api_key(self, url: str, token: str, app: str) -> str:
        """Ключ API застосунку `app`: наявний, а якщо нема — новий."""
        ...
