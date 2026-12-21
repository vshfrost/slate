"""Розбір тексту з чату в дію: `/version`, `/VERSION арг` → VERSION."""

from domain.identity.access import Action

# Команда, її дія й опис у меню «/»; порядок — як у підказці. Суфікс `@бот` прибирає адаптер каналу,
# тож тут його нема. Решта дій — кнопки, команд для них нема.
_MENU = (
    ("find", Action.SEARCH, "Знайти фільм чи серіал"),
    ("version", Action.VERSION, "Версія slate"),
    ("downloads", Action.DOWNLOADS, "Скачування"),
    ("now", Action.NOW, "Що зараз на стрімі та скачується"),
    ("wait", Action.WAIT, "Лист очікування"),
    ("watched", Action.WATCHED, "Переглянуте"),
    ("log", Action.LOG, "Журнал додавань"),
    ("series", Action.SERIES, "Серіали, за якими стежимо"),
)
# Кнопка під полем вводу: натискання приходить звичайним повідомленням з цим текстом.
FIND_BUTTON = "🔎 Знайти"
_COMMANDS = {f"/{name}": action for name, action, _ in _MENU}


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
