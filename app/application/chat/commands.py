"""Розбір тексту з чату в дію: `/version`, `/VERSION арг` → VERSION."""

from domain.identity.access import Action

# Команда, її дія й опис у меню «/»; порядок — як у підказці. Суфікс `@бот` прибирає адаптер каналу,
# тож тут його нема. Решта дій — кнопки, команд для них нема.
_MENU = (
    ("find", Action.SEARCH, "Знайти фільм чи серіал"),
    ("version", Action.VERSION, "Версія slate"),
    ("now", Action.NOW, "Що зараз на стрімі та скачується"),
    ("wait", Action.WAIT, "Лист очікування"),
    ("watched", Action.WATCHED, "Переглянуте"),
    ("log", Action.LOG, "Журнал додавань"),
    ("series", Action.SERIES, "Серіали, за якими стежимо"),
)
# Кнопки під полем вводу. FIND_BUTTON і NOW_BUTTON — як їх називають людині; напис на кнопці — команда, а під нею
# назва. З командою на початку натискання йде звичайним повідомленням-командою: Telegram для iPhone не прив'язує його до
# повідомлення бота, а групі з Group Privacy бот бачить лише команди й відповіді собі.
FIND_BUTTON = "🔎 Знайти"
NOW_BUTTON = "🍿 Що є"
MAIN_BUTTONS = (f"/find\n{FIND_BUTTON}", f"/now\n{NOW_BUTTON}")
# Текст кнопки (пробіли як є чи згорнуті) → команда. Голі назви — старі клавіатури, що ще лишилися в чатах.
_BUTTON_COMMANDS = {
    " ".join(text.split()): text.split()[0] for text in MAIN_BUTTONS
} | {FIND_BUTTON: "/find", NOW_BUTTON: "/now"}
_COMMANDS = {f"/{name}": action for name, action, _ in _MENU}


def button_command(text: str) -> str | None:
    """Команда, яку замінює кнопка під полем вводу; `None` — текст не кнопка."""
    return _BUTTON_COMMANDS.get(" ".join(text.split()))


def parse_command(text: str) -> Action | None:
    words = text.split(maxsplit=1)
    if not words:
        return None
    return _COMMANDS.get(words[0].lower())


def command_argument(text: str) -> str:
    """Те, що написано після команди: `/find дюна 2` → «дюна 2»."""
    words = text.split(maxsplit=1)
    return words[1].strip() if len(words) > 1 else ""


def command_menu() -> tuple[tuple[str, str], ...]:
    """(команда без `/`, опис) для меню каналу; службова `/version` — остання."""
    rows = sorted(_MENU, key=lambda row: row[1] is Action.VERSION)
    return tuple((name, description) for name, _, description in rows)


def available_commands() -> str:
    return ", ".join(_COMMANDS)
