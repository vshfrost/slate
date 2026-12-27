"""Помилки пошуку, які бачить людина."""

from domain.shared.errors import Conflict, DomainError


class NeedsConfirmation(Conflict):
    """Роздачу рядок не радить (не перевірена чи не годиться): людина мусить підтвердити."""

    code = "needs_confirmation"


class CatalogDown(DomainError):
    """Каталог назв не відповів: це не «нічого не знайдено»."""

    code = "catalog_unavailable"
