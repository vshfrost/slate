"""Чи знайдений твір — саме той, що просила людина: тоді питаємо «це він?», інакше даємо вибрати."""

from collections.abc import Sequence
from typing import Protocol


class Candidate(Protocol):
    @property
    def title(self) -> str: ...

    @property
    def year(self) -> int | None: ...


def sure_match[T: Candidate](
    title: str, year: int | None, found: Sequence[T]
) -> T | None:
    """Єдиний твір із назвою запиту (регістр не важить) і роком запиту, якщо його вказано; інакше `None`."""
    wanted = title.strip().casefold()
    exact = [
        found_title
        for found_title in found
        if found_title.title.strip().casefold() == wanted
        and (year is None or found_title.year == year)
    ]
    return exact[0] if len(exact) == 1 else None
