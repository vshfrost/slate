"""Жанри: зведення точної назви й основні жанри (`docs/new-ui/genres.md`)."""

MAIN_GENRES: tuple[str, ...] = ()


def exact_genre(name: str) -> str | None:
    """Точний жанр із назви в джерелі; `None` — назва порожня."""
    raise NotImplementedError


def main_genres(exact: str) -> tuple[str, ...]:
    """Основні жанри точного жанру за абеткою; порожньо — основного нема."""
    raise NotImplementedError
