"""Умови очікування одного запису листа: роздільність, діапазон, джерело, мови, автододавання (чисті функції).

У кожній категорії можна вибрати кілька значень, але не жодного. Мови беруться лише з налаштувань і лежать у їхньому порядку.
Початкові умови записує `initial` у мить додавання; пізніші зміни налаштувань записів не міняють.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from domain.settings.values import DEFAULT_LANGUAGES, DEFAULT_MIN_QUALITY
from domain.shared.errors import InvalidValue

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
    return Conditions(
        resolutions=RESOLUTIONS[RESOLUTIONS.index(min_quality) :],
        ranges=RANGES,
        sources=SOURCES if screeners else SOURCES[1:],
        languages=tuple(dict.fromkeys(languages)),
        auto_add=auto_add,
    )


def choose(wanted: Conditions, *, available: Sequence[str]) -> Conditions:
    """Умови, які вибрала людина, у канонічному вигляді (порядок, без повторів).

    `InvalidValue` з назвою поля: категорія порожня, значення чуже чи мова поза `available` (мови з налаштувань).
    """
    return Conditions(
        resolutions=_pick("resolutions", wanted.resolutions, RESOLUTIONS),
        ranges=_pick("ranges", wanted.ranges, RANGES),
        sources=_pick("sources", wanted.sources, SOURCES),
        languages=_pick("languages", wanted.languages, available),
        auto_add=wanted.auto_add,
    )


def searchable(conditions: Conditions, available: Sequence[str]) -> tuple[str, ...]:
    """Мови запису, що ще є в налаштуваннях (`available`), у порядку налаштувань: лише їх шукаємо."""
    return tuple(code for code in available if code in conditions.languages)


def needs_language(conditions: Conditions, available: Sequence[str]) -> bool:
    """Жодної мови запису в налаштуваннях не лишилось: запис просить вибрати мову."""
    return not searchable(conditions, available)


def _pick(field: str, values: Sequence[str], allowed: Sequence[str]) -> tuple[str, ...]:
    if not values:
        raise InvalidValue(field, f"Вибери хоча б одне значення: {', '.join(allowed)}")
    for value in values:
        if value not in allowed:
            raise InvalidValue(
                field, f"«{value}» не підходить, вибирай із: {', '.join(allowed)}"
            )
    return tuple(value for value in allowed if value in values)


# Умови запису, створеного без налаштувань (лише тести й міграція ззовні): типові налаштування.
DEFAULT_CONDITIONS = initial(
    languages=DEFAULT_LANGUAGES, min_quality=DEFAULT_MIN_QUALITY, screeners=False
)
