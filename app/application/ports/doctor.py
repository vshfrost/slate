"""Порти `slate doctor`: лише читання. Реалізує infrastructure; тести — фейки без root, systemd і мережі."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol


class ProbeFailed(Exception):
    """Сервіс не відповів чи відхилив запит; текст іде людині, без секретів."""


class Rejected(ProbeFailed):
    """Сервіс відповів, але не прийняв ключ, логін чи пароль."""


class NotAdmin(ProbeFailed):
    """Ключ дійсний, але без прав адміна."""


class Machine(Protocol):
    def is_root(self) -> bool: ...

    def settings(self) -> Mapping[str, str] | None:
        """Значення з `slate.env`; файлу нема → `None`."""
        ...

    def unit_active(self, name: str) -> bool:
        """Служба systemd (ім'я без `.service`) працює."""
        ...

    def strm_streams(self, folder: str) -> list[str]:
        """Рядок із кожного `.strm` теки, що веде на потік slate (`/stream?link=`); теки нема → порожньо."""
        ...


class Database(Protocol):
    def installed_heads(self) -> tuple[str, ...]:
        """Остання міграція встановленої версії slate."""
        ...

    def current_revisions(self, url: str) -> tuple[str, ...]:
        """Ревізія бази; порожньо — міграцій ще не було. База не відповіла → `ProbeFailed`."""
        ...

    def download_limit_gb(self, url: str) -> int | None:
        """Ліміт скачувань з налаштувань у базі, ГБ; ще не збережено → `None`. База не відповіла → `ProbeFailed`."""
        ...


@dataclass(frozen=True, slots=True)
class DownloadUsage:
    free_bytes: int | None
    # Сума розмірів торентів категорії `slate`.
    used_bytes: int


class Downloads(Protocol):
    def usage(self, url: str, user: str, password: str) -> DownloadUsage:
        """Вхід у qBittorrent, вільне місце й скачування `slate`. Не відповів → `ProbeFailed`, логін відхилено → `Rejected`."""
        ...


class Prowlarr(Protocol):
    def enabled_indexers(self, url: str, key: str) -> int:
        """Скільки індексаторів ввімкнено (приватні теж). Не відповів → `ProbeFailed`, ключ відхилено → `Rejected`."""
        ...


class JellyfinAdmin(Protocol):
    def library_names(self, url: str, key: str) -> set[str]:
        """Назви бібліотек. Не відповів → `ProbeFailed`, ключ недійсний → `Rejected`, без прав адміна → `NotAdmin`."""
        ...


class Internet(Protocol):
    def tvmaze(self, base_url: str) -> None:
        """Не відповів → `ProbeFailed`."""
        ...

    def wikidata(self, base_url: str) -> None:
        """Не відповів → `ProbeFailed`."""
        ...


@dataclass(frozen=True, slots=True)
class BotStanding:
    username: str
    in_group: bool
    is_admin: bool
    # Без privacy mode бот бачить усі повідомлення групи.
    sees_group_messages: bool


class TelegramProbe(Protocol):
    def standing(self, token: str, chat_id: str) -> BotStanding | None:
        """Токен недійсний → `None`. Telegram недоступний → `ProbeFailed`. `getUpdates` не викликається."""
        ...
