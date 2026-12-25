"""Друга спроба для 4K, що не прочиталась: кого повторюємо (чиста функція без мережі й запису)."""

from application.ports.searches import SearchRecord

MAX_PER_LANGUAGE = 4  # стільки повторів на мову


def second_try(record: SearchRecord) -> list[tuple[int, tuple[str, ...]]]:
    """Місця роздач для другої спроби й мови, заради яких їх обрано."""
    raise NotImplementedError
