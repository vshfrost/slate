"""Роздачі з індексатора: злиття двох пошуків, трейлери, рік із запиту (чисті функції)."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

_TRAILER = re.compile(r"\b(трейлер\w*|trailers?|samples?|тизер\w*)\b", re.IGNORECASE)
# Рік наприкінці запиту: «Дюна 2021», «Dune (2024)».
_QUERY_YEAR = re.compile(r"^(.*?\S)\s+\(?((?:19|20)\d{2})\)?$")
# Номер сезону наприкінці запиту: «Архів 67 сезон», «Архів сезон 67», «Архів S67».
_QUERY_SEASON = re.compile(
    r"^(?P<title>.*?\S)\s+(?:(?P<before>\d{1,4})\s+сезон|сезон\s+(?P<after>\d{1,4})|s(?P<short>\d{1,4}))$",
    re.IGNORECASE,
)
_CYRILLIC = re.compile(r"[а-яіїєґ]", re.IGNORECASE)


@dataclass(frozen=True, slots=True, kw_only=True)
class FoundRelease:
    """Роздача, як її віддав індексатор. `link` — без apikey; `seeders < 0` — невідомо."""

    title: str
    indexer: str
    link: str
    size: int = 0
    seeders: int = -1
    leechers: int = 0
    category: int | None = None
    info_hash: str = ""  # з індексатора; порожньо — невідомий
    torrent_url: str = ""  # .torrent топіка без apikey; порожньо — лише magnet
    page_url: str = ""  # `infoUrl` індексатора, як прийшов; порожньо — адреси нема


def merge_releases(
    releases: Sequence[FoundRelease],
) -> tuple[list[FoundRelease], int]:
    """(роздачі без дублів, кількість трейлерів і семплів).

    Дубль — той самий лінк або той самий трекер і назва; лишається перший.
    """
    links: set[str] = set()
    names: set[tuple[str, str]] = set()
    kept: list[FoundRelease] = []
    for release in releases:
        name = (release.indexer.casefold(), " ".join(release.title.casefold().split()))
        if release.link in links or name in names:
            continue
        links.add(release.link)
        names.add(name)
        kept.append(release)
    films = [r for r in kept if not _TRAILER.search(r.title)]
    return films, len(kept) - len(films)


def split_year(text: str, current_year: int) -> tuple[str, int | None]:
    """«Дюна 2021» → («Дюна», 2021). Майбутній «рік» — частина назви («Blade Runner 2049»)."""
    match = _QUERY_YEAR.match(text)
    if match is None or int(match[2]) > current_year + 1:
        return text, None
    return match[1], int(match[2])


def split_season(text: str) -> tuple[str, int | None]:
    """«Архів S67» → («Архів», 67); без маркера сезону запит лишається цілим.

    Маркер — лише в кінці: «67 сезон», «сезон 67», «S67» (без урахування регістру). Число без маркера («1923», «Дюна 2021») —
    частина назви. Межі сезонів тут не перевіряються: нуль чи сезон понад кількість віддаються як є.
    """
    match = _QUERY_SEASON.match(text)
    if match is None:
        return text, None
    return match["title"], int(match["before"] or match["after"] or match["short"])


def other_language(title: str) -> str:
    """Мова каталогу для другої назви: кирилична назва → англійська, інша → українська."""
    return "en-US" if _CYRILLIC.search(title) else "uk-UA"
