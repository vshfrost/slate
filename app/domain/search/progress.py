"""Рядок ходу пошуку для повідомлення «Зрозумів, шукаю …»."""

TRACKERS_LINE = "Питаю трекери"

_ONE, _FEW, _MANY = "роздачу", "роздачі", "роздач"
_TEENS = range(11, 15)  # 11–14 — «роздач», а не за останньою цифрою


def progress_line(found: int, checked: int) -> str:
    """Ще нема роздач, що підуть на перевірку, — трекери питають; далі скільки їх знайдено й перевірено."""
    if found == 0:
        return TRACKERS_LINE
    return f"Знайдено {found} {_release_form(found)}, перевірено {checked}"


def _release_form(count: int) -> str:
    """Знахідний відмінок: 1 роздачу, 2 роздачі, 5 роздач (11–14 — «роздач»)."""
    if count % 100 in _TEENS:
        return _MANY
    match count % 10:
        case 1:
            return _ONE
        case 2 | 3 | 4:
            return _FEW
        case _:
            return _MANY
