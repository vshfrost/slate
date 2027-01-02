"""Помилки пошуку, які бачить людина."""

from domain.shared.errors import Conflict, DomainError


class NeedsConfirmation(Conflict):
    """Роздачу рядок не радить (не перевірена чи не годиться): людина мусить підтвердити."""

    code = "needs_confirmation"


class NeedsReplaceConfirmation(Conflict):
    """Стрім видалить скачану версію: людина мусить підтвердити заміну."""

    code = "needs_replace_confirmation"


class SpeedDropped(Conflict):
    """Замір застарів, а новий показав, що для перегляду без завантаження швидкості бракує."""

    code = "speed_dropped"


class CatalogDown(DomainError):
    """Каталог назв не відповів: це не «нічого не знайдено»."""

    code = "catalog_unavailable"
