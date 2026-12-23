"""Помилки пошуку, які бачить людина."""

from domain.shared.errors import Conflict


class NeedsConfirmation(Conflict):
    """Роздачу рядок не радить (не перевірена чи не годиться): людина мусить підтвердити."""

    code = "needs_confirmation"
