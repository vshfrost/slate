"""Чи знайдений твір — саме той, що просила людина: тоді питаємо «це він?», інакше даємо вибрати."""

from collections.abc import Sequence
from typing import Any


def sure_match(title: str, year: int | None, found: Sequence[Any]) -> Any | None:
    raise NotImplementedError
