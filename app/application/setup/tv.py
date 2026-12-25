"""`slate tv`: дані для телевізора й, за згодою, новий пароль користувача `tv`."""

from collections.abc import Callable

from application.ports.setup import JellyfinServers, Network, Prompter, SettingsFile
from application.setup.steps import (
    API_PORT,
    DEFAULT_JELLYFIN_PORT,
    JELLYFIN_API_KEY,
    JELLYFIN_PORT,
    JELLYFIN_URL,
    LAN_IP,
)
from application.setup.tv_access import (
    HIDDEN_PASSWORD,
    SHOWN_ONCE,
    TV_USER,
    address_lines,
    renew_tv,
)
from application.setup.wizard import SetupError

_NOT_ROOT = "slate tv читає налаштування slate: запусти від root (sudo slate tv)"
_NOT_SET_UP = "Jellyfin ще не налаштований: спершу запусти sudo slate setup"
_NO_ADDRESS = "Не знаю адреси сервера: підключи його до мережі й повтори: sudo slate tv"
NEW_PASSWORD = "tv:new_password"  # noqa: S105 — ключ питання, не секрет


class ShowTv:
    """Показує адреси й логін; пароль `tv` Jellyfin не віддає, тож його лише міняють."""

    def __init__(
        self,
        settings: SettingsFile,
        network: Network,
        jellyfin: JellyfinServers,
        prompter: Prompter,
        new_pin: Callable[[], str],
    ) -> None:
        self._settings = settings
        self._network = network
        self._jellyfin = jellyfin
        self._prompter = prompter
        self._new_pin = new_pin

    def execute(self) -> None:
        """Помилка запуску → `SetupError` з одним зрозумілим повідомленням, нічого не показавши."""
        try:
            values = self._settings.read()
        except PermissionError:
            raise SetupError(_NOT_ROOT) from None
        url, key = values.get(JELLYFIN_URL), values.get(JELLYFIN_API_KEY)
        if not url or not key:
            raise SetupError(_NOT_SET_UP)
        found = self._network.default_route_address()
        ip = found.address if found else values.get(LAN_IP)
        if not ip:
            raise SetupError(_NO_ADDRESS)
        exists = TV_USER in self._jellyfin.user_names(url, key)
        port = values.get(JELLYFIN_PORT) or DEFAULT_JELLYFIN_PORT
        lines = [*address_lines(ip, port, values.get(API_PORT)), f"Логін: {TV_USER}"]
        if exists:
            lines.append(f"Пароль: {HIDDEN_PASSWORD}")
        for line in (*lines, ""):
            self._prompter.say(line)
        question = (
            "Створити новий пароль для tv? Старий перестане діяти"
            if exists
            else "Користувача tv у Jellyfin нема. Створити його з новим паролем?"
        )
        if not self._prompter.confirm(NEW_PASSWORD, question, default=False):
            self._prompter.say("Пароль tv не змінено.")
            return
        password = renew_tv(self._jellyfin, url, key, self._new_pin)
        self._prompter.say(f"Новий пароль: {password}")
        self._prompter.say("")
        self._prompter.say(SHOWN_ONCE)
