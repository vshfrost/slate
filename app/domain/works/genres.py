"""Жанри: зведення точної назви й основні жанри. Таблиці дослівно за `docs/new-ui/genres.md`."""

import re
from functools import cache
from typing import Final

# Основні жанри колекції за абеткою й слова, за якими точний жанр до них належить.
_MAIN: Final[dict[str, tuple[str, ...]]] = {
    "Action": (
        "action",
        "superhero",
        "martial arts",
        "girls with guns",
        "chase",
        "swashbuckler",
    ),
    "Adventure": ("adventure", "swashbuckler", "road movie"),
    "Animation": ("animation", "animated", "anime", "cartoon"),
    "Anime": ("anime",),
    "Biography": ("biography", "biographical", "biopic"),
    "Children": ("children", "children's"),
    "Comedy": ("comedy", "comedic", "parody", "satire", "slapstick"),
    "Crime": ("crime", "gangster", "heist", "mafia", "detective", "noir", "police"),
    "Documentary": ("documentary", "docudrama", "nature"),
    "Drama": ("drama", "docudrama", "melodrama", "tragedy", "legal", "medical"),
    "Family": ("family",),
    "Fantasy": ("fantasy", "supernatural", "fairy tale"),
    "History": ("history", "historical", "period"),
    "Horror": ("horror", "slasher", "zombie", "vampire"),
    "Music": ("music", "musical"),
    "Mystery": ("mystery", "detective", "whodunit"),
    "Romance": ("romance", "romantic", "melodrama"),
    "Science Fiction": (
        "science fiction",
        "sci-fi",
        "cyberpunk",
        "dystopian",
        "space opera",
    ),
    "Sports": ("sport", "sports"),
    "Thriller": ("thriller", "espionage", "spy", "suspense"),
    "War": ("war", "anti-war"),
    "Western": ("western",),
}

MAIN_GENRES: Final[tuple[str, ...]] = tuple(_MAIN)

# Те саме поняття, записане по-різному (ключ — у нижньому регістрі).
_SAME: Final[dict[str, str]] = {
    "science-fiction": "Science Fiction",
    "science fiction": "Science Fiction",
    "sci-fi": "Science Fiction",
    "children's": "Children",
    "children": "Children",
    "historical": "History",
    "history": "History",
    "musical": "Music",
    "music": "Music",
    "romantic": "Romance",
    "romance": "Romance",
    "biographical": "Biography",
    "biography": "Biography",
    "animated": "Animation",
    "animation": "Animation",
    "sport": "Sports",
    "sports": "Sports",
    "comedic": "Comedy",
    "comedy": "Comedy",
}

_ENDING: Final = re.compile(r"\s+(?:film|television series)$", re.IGNORECASE)


def exact_genre(name: str) -> str | None:
    """Точний жанр із назви в джерелі; `None` — назва порожня.

    Прибирає пробіли по краях і кінцеве ` film` чи ` television series`, замінює за таблицею без урахування регістру,
    решту лишає як у джерелі з великою першою літерою.
    """
    name = _ENDING.sub("", name.strip()).strip()
    if not name:
        return None
    same = _SAME.get(name.casefold())
    return same if same is not None else name[0].upper() + name[1:]


def _has_words(exact: str, phrase: str) -> bool:
    return (
        re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", exact, re.IGNORECASE)
        is not None
    )


@cache
def main_genres(exact: str) -> tuple[str, ...]:
    """Основні жанри точного жанру за абеткою: слова порівнюються цілими, без урахування регістру."""
    return tuple(
        main
        for main, phrases in _MAIN.items()
        if any(_has_words(exact, phrase) for phrase in phrases)
    )
