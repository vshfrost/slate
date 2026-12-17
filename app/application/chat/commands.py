"""Розбір тексту з чату в дію: `/version`, `/VERSION арг` → VERSION."""

from domain.identity.access import Action

# Команда → дія. Суфікс `@бот` прибирає notificator, тож тут його нема.
# Решта дій — кнопки чи звичайний текст, команд для них нема.
_COMMANDS = {
    f"/{action.value}": action
    for action in (
        Action.VERSION,
        Action.DOWNLOADS,
        Action.NOW,
        Action.WAIT,
        Action.WATCHED,
        Action.LOG,
        Action.SERIES,
    )
}


def parse_command(text: str) -> Action | None:
    words = text.split(maxsplit=1)
    if not words:
        return None
    return _COMMANDS.get(words[0].lower())


def available_commands() -> str:
    return ", ".join(_COMMANDS)
