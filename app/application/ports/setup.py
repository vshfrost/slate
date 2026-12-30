"""Порти майстра `slate setup`: розмова з людиною, файл налаштувань, мережа, теки, фаєрвол."""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class LanAddress:
    address: str
    prefix: int
    # Адреса видана на строк (DHCP): після перезапуску роутера може змінитися.
    dynamic: bool
    # Інтерфейс, на якому адреса (для вибору за типовим маршрутом).
    interface: str = ""


@dataclass(frozen=True, slots=True)
class FirewallRule:
    """Дозволити порт (`tcp` чи `udp`) для локальної мережі `source` (CIDR)."""

    source: str
    port: int
    proto: str = "tcp"


@dataclass(frozen=True, slots=True)
class ChecklistRow:
    """Рядок списку з позначками; `fixed` — позначку не змінити (її знімають деінде)."""

    label: str
    note: str = ""
    marked: bool = False
    fixed: bool = False


@dataclass(frozen=True, slots=True)
class ChecklistResult:
    """Підсумок списку: позначки рядків у тому ж порядку; `action` — номер вибраного додаткового рядка."""

    marked: tuple[bool, ...]
    action: int | None = None


class Prompter(Protocol):
    """Розмова з людиною. `key` — стабільний ідентифікатор питання (для відповідей з файлу)."""

    def say(self, text: str) -> None: ...

    def ask(self, key: str, text: str, default: str | None = None) -> str: ...

    def ask_secret(self, key: str, text: str) -> str:
        """Ввід без відлуння; значення ніколи не виводиться назад."""
        ...

    def confirm(self, key: str, text: str, *, default: bool = True) -> bool: ...

    def checklist(
        self,
        key: str,
        heading: str,
        rows: Sequence[ChecklistRow],
        actions: Sequence[str] = (),
    ) -> ChecklistResult | None:
        """Список з позначками (стрілки, пробіл, Enter); `None` — це не інтерактивний термінал або відповіді з файлу."""
        ...

    def has_answer(self, key: str) -> bool:
        """Відповідь на це питання задана наперед (файл `--answers`); у розмові з людиною — ніколи."""
        ...


class SettingsFile(Protocol):
    def read(self) -> Mapping[str, str]: ...

    def update(self, values: Mapping[str, str]) -> None:
        """Записує лише ці ключі; решта рядків файлу лишається як була."""
        ...


class DatabaseSettings(Protocol):
    """Налаштування, що живуть у базі, а не у файлі: питання майстра ті самі, ключі — ключі файлу налаштувань."""

    keys: frozenset[str]

    def read(self) -> Mapping[str, str]:
        """Лише ті з `keys`, що вже збережені в базі."""
        ...

    def update(self, values: Mapping[str, str]) -> None: ...


class Network(Protocol):
    def lan_addresses(self) -> list[LanAddress]: ...

    def default_route_address(self) -> LanAddress | None:
        """Адреса інтерфейсу, яким іде типовий маршрут; типового маршруту (мережі) нема → `None`."""
        ...


class SystemInfo(Protocol):
    def timezone(self) -> str | None:
        """Назва IANA з системи; визначити не вдалося → `None`."""
        ...

    def free_gb(self, path: str) -> float:
        """Вільне місце на диску, де лежить (чи буде лежати) `path`, у ГБ."""
        ...


class StrmFiles(Protocol):
    def replace_host(self, root: str, old: str, new: str) -> int:
        """У `.strm` slate (рядок `http://<old>:<порт>/stream?link=…`) міняє `old` на `new`; повертає кількість змінених файлів.

        Чужі `.strm` і адреси з іншим хостом (ім'я замість IP) не чіпає.
        """
        ...


class ServiceRestart(Protocol):
    def restart(self) -> None:
        """Перезапускає працюючі служби slate, щоб вони прочитали нові налаштування."""
        ...


class Folders(Protocol):
    def ensure(self, path: str, *, owner: str, group: str, mode: int) -> None: ...


class PortProbe(Protocol):
    def is_busy(self, port: int) -> bool:
        """Порт уже слухає якась програма (на будь-якій адресі сервера)."""
        raise NotImplementedError


class Firewall(Protocol):
    def has_rule(self, rule: FirewallRule) -> bool: ...

    def allow(self, rule: FirewallRule) -> None: ...

    def delete(self, rule: FirewallRule) -> None:
        """Прибирає правило `allow`; такого правила нема — нічого не робить."""
        ...


@dataclass(frozen=True, slots=True)
class BotInfo:
    username: str


@dataclass(frozen=True, slots=True)
class GroupMessage:
    """Перша команда від людини в групі, яку побачив бот."""

    chat_id: str
    author_id: str
    author_name: str


class TelegramBots(Protocol):
    def get_me(self, token: str) -> BotInfo | None:
        """Токен хибний → `None`. Telegram недоступний → `SetupError`."""
        ...

    def wait_for_group_command(
        self, token: str, wait_seconds: float, on_text: Callable[[], None]
    ) -> GroupMessage | None:
        """Чекає нову команду людини в групі; за `wait_seconds` її нема → `None`.

        На кожен звичайний текст людини в групі викликає `on_text` і чекає далі.
        Повідомлення, що були до першого виклику, пропускаються.
        """
        ...

    def show_button(self, token: str, chat_id: str, text: str) -> None:
        """Надсилає в групу `text` із двома постійними кнопками під полем вводу для всіх: пошук і «Що є».

        Telegram не прийняв → `SetupError`.
        """
        ...


class ServiceUnavailable(Exception):
    """Сервіс не відповів або відхилив запит; текст — для людини, без секретів."""


class QBittorrentProfile(Protocol):
    """Профіль qBittorrent на сервері: конфіг і systemd-юніт."""

    def read_conf(self) -> str | None:
        """Текст `qBittorrent.conf`; файла ще нема → `None`."""
        ...

    def new_salt(self) -> bytes:
        """Нова випадкова сіль для хешу пароля."""
        ...

    def is_running(self) -> bool: ...

    def stop(self) -> None: ...

    def write_conf(self, text: str) -> None: ...

    def start(self) -> None: ...


class QBittorrentApi(Protocol):
    def torrents(self, url: str, user: str, password: str) -> int:
        """Входить і рахує торенти — так само, як це робить slate. Не відповів чи відхилив вхід → `ServiceUnavailable`."""
        ...


class TorrServerApi(Protocol):
    def settings(self, url: str) -> dict[str, Any]:
        """Поточні налаштування TorrServer. Не відповів → `ServiceUnavailable`."""
        ...

    def apply(self, url: str, settings: dict[str, Any]) -> None:
        """Записує налаштування повністю (TorrServer замінює їх цілком). Відхилив → `ServiceUnavailable`."""
        ...

    def torrents(self, url: str) -> int:
        """Кількість торентів у TorrServer — так slate бачить сервіс."""
        ...


@dataclass(frozen=True, slots=True)
class IndexerOffer:
    """Публічний індексатор зі схем Prowlarr; `added` — уже доданий."""

    name: str
    added: bool


class ProwlarrServer(Protocol):
    """Prowlarr з уже відомим ключем. Не відповідає чи відхилив ключ → `SetupError`."""

    def ensure_flaresolverr(self, url: str) -> int:
        """Проксі FlareSolverr і тег для нього (наявні не дублюються); повертає id тегу."""
        ...

    def set_login(self, username: str, password: str) -> bool:
        """Вхід за логіном і паролем. Користувач уже задав свій вхід → нічого не міняє й повертає `False`."""
        ...

    def public_indexers(self) -> list[IndexerOffer]: ...

    def offer(self, name: str) -> IndexerOffer | None:
        """Індексатор за назвою зі схем Prowlarr (будь-який, і з акаунтом); схеми нема → `None`."""
        ...

    def has_indexers(self) -> bool:
        """У Prowlarr є хоч один індексатор."""
        ...

    def add_indexer(
        self,
        name: str,
        tag: int,
        *,
        username: str | None = None,
        password: str | None = None,
    ) -> str | None:
        """Додає за схемою (з логіном і паролем для трекерів з акаунтом). Prowlarr не прийняв → причина текстом, інакше `None`."""
        ...

    def remove_indexer(self, name: str) -> None:
        """Прибирає доданий індексатор; його нема → нічого не робить."""
        ...


class ProwlarrAccess(Protocol):
    def read_api_key(self) -> str:
        """Ключ із `config.xml` Prowlarr; файлу нема → `SetupError`."""
        ...

    def connect(self, base_url: str, api_key: str) -> ProwlarrServer: ...

    def bind_address(self) -> str:
        """Адреса, на якій Prowlarr слухає (`BindAddress` у `config.xml`); не задана → `*`."""
        ...

    def set_bind_address(self, address: str) -> bool:
        """Пише адресу в `config.xml`; `True`, якщо файл змінився (потрібен перезапуск)."""
        ...

    def restart(self) -> bool:
        """Перезапускає службу й чекає відповіді API; не піднявся → `False`."""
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

    def user_names(self, url: str, token: str) -> set[str]:
        """Імена всіх користувачів Jellyfin; `token` — сесія адміна чи ключ API."""
        ...

    def create_user(self, url: str, token: str, name: str, password: str) -> None:
        """Користувач без прав адміна, якому видно всі бібліотеки."""
        ...

    def set_user_password(self, url: str, token: str, name: str, password: str) -> None:
        """Новий пароль користувача (старий перестає діяти). Користувача нема → `SetupError`."""
        ...

    def group_libraries(
        self, url: str, token: str, name: str, libraries: Collection[str]
    ) -> None:
        """Вмикає в користувача `name` вбудоване групування Jellyfin для бібліотек із назвами `libraries`.

        Решта його налаштувань і вже згруповані бібліотеки лишаються; усе згруповано → нічого не пишеться.
        Користувача нема чи Jellyfin не прийняв → `SetupError`.
        """
        ...


class LibraryRefresh(Protocol):
    """Просить Jellyfin перечитати бібліотеки; `key` — ключ API. Недоступний чи відхилив → `ServiceUnavailable`."""

    def refresh(self, url: str, key: str) -> None: ...


class JellyfinPlugins(Protocol):
    """Плагіни Jellyfin за API; `key` — ключ API адміна. Недоступний чи відхилив → `ServiceUnavailable`."""

    def plugin_id(self, url: str, key: str, name: str) -> str | None:
        """Id встановленого й завантаженого плагіна `name`; нема → `None`."""
        ...

    def install(self, url: str, key: str, name: str) -> None:
        """Ставить плагін із каталогу Jellyfin. Каталог його не знає → `ServiceUnavailable`."""
        ...

    def restart(self, url: str, key: str) -> None:
        """Перезапускає Jellyfin і чекає, доки він знову відповість."""
        ...

    def configuration(self, url: str, key: str, plugin_id: str) -> dict[str, Any]: ...

    def set_configuration(
        self, url: str, key: str, plugin_id: str, configuration: dict[str, Any]
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class ChatPerson:
    """Людина, яка вже зареєстрована в slate через чат."""

    name: str
    chat_user_id: str


@dataclass(frozen=True, slots=True)
class LegacyFolder:
    """Що знайдено в теці старого агента."""

    # Імена людей зі старої історії переглянутого.
    names: Sequence[str]
    has_waitlist: bool


class LegacyImport(Protocol):
    def inspect(self, folder: str) -> LegacyFolder:
        """Теки нема чи в ній нема файлів старого агента → `SetupError` з переліком, що шукали."""
        ...

    def chat_people(self) -> list[ChatPerson]: ...

    def run(
        self, folder: str, users: Mapping[str, str], waitlist_owner: str | None
    ) -> str:
        """Запускає імпорт (`docs/import.md`), повертає звіт; відмова імпорту → `SetupError`."""
        ...


class ServiceLauncher(Protocol):
    def enable(self, unit: str) -> None:
        """Вмикає юніт на старт при завантаженні; не вдалося → `SetupError`."""
        ...

    def restart(self, unit: str) -> str | None:
        """Перезапускає юніт systemd, щоб він прочитав нові налаштування. Не запустився → причина, інакше `None`."""
        ...

    def is_active(self, unit: str) -> bool: ...

    def stop(self, unit: str) -> None:
        """Зупиняє юніт; не вдалося → `SetupError`."""
        ...


class LidPower(Protocol):
    """Сон ноутбука при закритті кришки."""

    def has_lid(self) -> bool: ...

    def keep_awake_when_closed(self) -> None:
        """Закрита кришка не присипляє сервер; налаштування лишається після перезавантаження."""
        ...
