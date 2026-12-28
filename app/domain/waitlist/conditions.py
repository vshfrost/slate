"""Умови очікування одного запису листа: роздільність, діапазон, джерело, мови, автододавання (чисті функції).

У кожній категорії можна вибрати кілька значень, але не жодного. Мови беруться лише з налаштувань і лежать у їхньому порядку.
Початкові умови записує `initial` у мить додавання; пізніші зміни налаштувань записів не міняють.
"""

from collections.abc import Sequence
from dataclasses import dataclass

RESOLUTIONS = ("720p", "1080p", "4K")
RANGES = ("SDR", "HDR", "Dolby Vision")
# `cam` — екранка (так само називає її розбір назви роздачі).
SOURCES = ("cam", "web-dl", "bluray", "remux")


@dataclass(frozen=True, slots=True)
class Conditions:
    """Кожна категорія — значення в порядку констант вище; мови — у порядку налаштувань на мить вибору."""

    resolutions: tuple[str, ...]
    ranges: tuple[str, ...]
    sources: tuple[str, ...]
    languages: tuple[str, ...]
    auto_add: bool


def initial(
    *,
    languages: Sequence[str],
    min_quality: str,
    screeners: bool,
    auto_add: bool = True,
) -> Conditions:
    """Умови нового запису з поточних налаштувань."""
    raise NotImplementedError


def choose(wanted: Conditions, *, available: Sequence[str]) -> Conditions:
    """Умови, які вибрала людина, у канонічному вигляді (порядок, без повторів).

    `InvalidValue` з назвою поля: категорія порожня, значення чуже чи мова поза `available` (мови з налаштувань).
    """
    raise NotImplementedError


def searchable(conditions: Conditions, available: Sequence[str]) -> tuple[str, ...]:
    """Мови запису, що ще є в налаштуваннях (`available`), у порядку налаштувань: лише їх шукаємо."""
    raise NotImplementedError


def needs_language(conditions: Conditions, available: Sequence[str]) -> bool:
    """Жодної мови запису в налаштуваннях не лишилось: запис просить вибрати мову."""
    raise NotImplementedError
