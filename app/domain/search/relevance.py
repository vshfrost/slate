"""Чи роздача — того твору, який шукали (чисті функції без мережі й запису).

Назва роздачі ділиться на варіанти («Паразити / Parasite»), кожен обрізається до позначок якості, року й сезону
та порівнюється з назвами твору. Певний збіг — той, коли й запит дослівно називає знайдений каталогом твір.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Literal

from domain.releases.seasons import title_episodes
from domain.search.releases import split_year

type Fit = Literal["match", "doubt", "other"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Work:
    """Що каталог знає про знайдений твір: назви всіма мовами, рік і сезони серіалу."""

    kind: Literal["movie", "tv"]
    names: tuple[str, ...]
    year: int | None = None
    seasons: frozenset[int] = field(default_factory=frozenset)  # порожньо — невідомо
    imdb_id: str | None = None


@dataclass(frozen=True, slots=True)
class _Name:
    words: tuple[str, ...]
    part: int | None  # None — не названа (те саме, що перша); 0 — збірка частин


_I = re.IGNORECASE
_DASH = r"\s*[-–—]\s*"
_SEASONS = [
    re.compile(rf"\bS(\d{{1,2}})(?:{_DASH}S?(\d{{1,2}}))?(?!\d)", _I),
    re.compile(
        rf"(?:сезон\w*|season\w*)\s*:?\s*(\d{{1,2}})(?:{_DASH}(\d{{1,2}}))?(?!\d)", _I
    ),
    re.compile(
        rf"(?<!\d)(\d{{1,2}})(?:{_DASH}(\d{{1,2}}))?(?:\s*-?[иі]?й)?\s*(?:сезон|season)",
        _I,
    ),
]
_YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?![\dpi])")
_YEAR_RANGE = re.compile(rf"(?<!\d)((?:19|20)\d{{2}}){_DASH}((?:19|20)\d{{2}})(?!\d)")
# Звідси й далі в назві вже не назва твору.
_AFTER_NAME = re.compile(
    r"\bS\d{1,2}(?!\d)|\b\d{1,2}x\d{2}\b"
    rf"|(?:\d{{1,2}}(?:{_DASH}\d{{1,2}})?(?:\s*-?[иі]?й)?\s*)?(?:сезон|season)"
    rf"|\d+(?:{_DASH}\d+)?\s*(?:сер[іи][яїий]|(?:з|из|of)\s+\d)|\bсер[іи][яїий]\s*\d"
    r"|\b(?:2160p|1080[pi]|720p|480p|4k|uhd|web-?dl|web-?rip|web|bdrip|brrip|bdremux|remux"
    r"|hdtv|blu-?ray|dvdrip|hdrip|camrip|hdcam|cam|hdts|ts|ukr|hdr(?:10)?|sdr|dv)\b",
    _I,
)
_BRACKETS = re.compile(r"\(([^()\[\]]*)\)|\[([^\[\]]*)\]")
_LEADING_TAGS = re.compile(r"^(?:\s*\[[^\]]*\])+")
_ALIASES = re.compile(r"[/|]")

_NUMBERS = {
    word: number
    for number, words in enumerate(
        (
            "1 i one перша первая",
            "2 ii two друга вторая",
            "3 iii three третя третья",
            "4 iv four четверта четвертая",
            "5 v five пята пятая",
            "6 vi six шоста шестая",
            "7 vii seven сьома седьмая",
            "8 viii eight восьма восьмая",
            "9 ix nine девята девятая",
        ),
        1,
    )
    for word in words.split()
}
_NUMBER = "|".join(sorted(_NUMBERS, key=len, reverse=True))
_PART_WORD = r"(?:part|chapter|volume|vol|частина|часть|розділ|глава|том)"
_PART = re.compile(rf"\b{_PART_WORD} ({_NUMBER})\b|\b({_NUMBER}) {_PART_WORD}\b")
_PART_RANGE = re.compile(rf"\b{_PART_WORD}\w*\s*\d{_DASH}\d", _I)
# Номер наприкінці назви — частина («Дюна 2»); «one» чи «i» так не читаються.
_TRAILING = re.compile(r" ([1-9]|ii|iii|iv|v|vi|vii|viii|ix)$")


def _plain(text: str) -> str:
    """Без регістру, апострофів, розділових знаків і латинських діакритик."""
    chars: list[str] = []
    for char in unicodedata.normalize("NFKD", text.casefold().replace("ё", "е")):
        if unicodedata.combining(char) and chars and chars[-1].isascii():
            continue
        chars.append(char)
    joined = unicodedata.normalize("NFC", "".join(chars))
    joined = re.sub(r"['’ʼ`]", "", joined).replace("&", " and ")
    return " ".join(re.sub(r"[\W_]+", " ", joined).split())


def _name(text: str) -> _Name | None:
    plain = _plain(text)
    part: int | None = None
    found = _PART.search(plain)
    if _PART_RANGE.search(text):
        part, plain = 0, _plain(_PART_RANGE.split(text)[0])
    elif found:
        part = _NUMBERS[found[1] or found[2]]
        plain = f"{plain[: found.start()]} {plain[found.end() :]}"
    elif trailing := _TRAILING.search(plain):
        part, plain = _NUMBERS[trailing[1]], plain[: trailing.start()]
    words = tuple(plain.split())
    return _Name(words, part) if words else None


def named_seasons(text: str) -> frozenset[int]:
    """Сезони, названі в тексті: «S02», «1-3 сезон»."""
    found: set[int] = set()
    for pattern in _SEASONS:
        for match in pattern.finditer(text):
            first = int(match[1])
            last = int(match[2]) if match[2] else first
            found.update(range(first, max(first, last) + 1))
    return frozenset(found)


def _cut(segment: str, current_year: int) -> str:
    """Назва з початку варіанта: до позначок якості, сезону чи року."""
    segment = segment.strip(" .-_,:")
    marker = _AFTER_NAME.search(segment)
    if marker:
        segment = segment[: marker.start()]
    # Рік на початку — сама назва («1917», «2012»).
    years = [
        m.start()
        for m in _YEAR.finditer(segment)
        if m.start() > 0 and int(m[0]) <= current_year + 1
    ]
    return segment[: years[-1]] if years else segment


def _spaced(release: str) -> str:
    """«Parasite.2019.1080p» → «Parasite 2019 1080p»."""
    release = release.replace("_", " ")
    if release.count(".") > release.count(" "):
        release = release.replace(".", " ")
    return _LEADING_TAGS.sub("", release).strip()


def title_variants(release: str, current_year: int) -> list[str]:
    """Назви твору з назви роздачі: «Паразити / Parasite (2019)» → обидві."""
    release = _spaced(release)
    inside = [a or b for a, b in _BRACKETS.findall(release)]
    outside = release
    while _BRACKETS.search(outside):
        outside = _BRACKETS.sub(" / ", outside)
    segments = [s for text in (outside, *inside) for s in _ALIASES.split(text)]
    return [cut for s in segments if (cut := _cut(s, current_year).strip(" .-_,:"))]


def _aliases(release: str, current_year: int) -> list[_Name]:
    variants = title_variants(release, current_year)
    return [n for text in variants if (n := _name(text)) is not None]


def _fits_year(release: str, expected: int, current_year: int) -> bool:
    """Рік у назві не названо або серед названих є потрібний."""
    for first, last in _YEAR_RANGE.findall(release):
        if int(first) <= expected <= int(last):
            return True
    years = {
        int(m[0])
        for m in _YEAR.finditer(release)
        if m.start() > 0 and int(m[0]) <= current_year + 1
    }
    return not years or expected in years


def _same(first: _Name, second: _Name) -> bool:
    return first.words == second.words and (
        0 in (first.part, second.part) or (first.part or 1) == (second.part or 1)
    )


def _overlaps(first: _Name, second: _Name) -> bool:
    """Одна назва починається з другої («Дюна» і «Дюна Мессія»)."""
    length = min(len(first.words), len(second.words))
    return first.words[:length] == second.words[:length]


def _digit_fragment(alias: _Name, name: _Name) -> bool:
    """Назва роздачі — лише цифри й коротша за назву твору («[12]», «(12.12.2025)»): не початок назви."""
    return len(alias.words) < len(name.words) and all(w.isdigit() for w in alias.words)


def _other_part(first: _Name, second: _Name) -> bool:
    return (
        _overlaps(first, second)
        and 0 not in (first.part, second.part)
        and (first.part or 1) != (second.part or 1)
    )


def _by_name(
    release: str, current_year: int, asked: _Name | None, known: list[_Name], sure: bool
) -> Fit:
    """Вердикт за назвами; `match` — варіант назви роздачі дослівно називає твір."""
    aliases = _aliases(release, current_year)
    if not aliases:
        return "doubt"
    names = known if asked is None else [*known, asked]
    if any(_same(alias, name) for alias in aliases for name in names):
        return "match"
    # Інша частина — коли певні, про який твір мова, або номер назвав сам запит.
    strict = sure or (asked is not None and asked.part is not None)
    if strict and any(_other_part(a, n) for a in aliases for n in names):
        return "other"
    overlaps = any(
        _overlaps(a, n) and not _digit_fragment(a, n) for a in aliases for n in names
    )
    return "doubt" if overlaps else "other"


def judge(  # noqa: PLR0913 — вибраний тайтл і сезон окремими іменованими аргументами
    release: str,
    *,
    query: str,
    work: Work | None,
    current_year: int,
    chosen: bool = False,
    season: int | None = None,
) -> Fit:
    """`other` — роздача іншого твору чи сезону; `doubt` — збіг сумнівний.

    `chosen` — твір вибрала людина, тож він певний, а рік і сезон запиту не важать: рік бере твір, сезон — `season`.
    """
    title, query_year = split_year(query, current_year)
    if chosen:
        query_year = None
    wanted_seasons = (
        frozenset({season})
        if season is not None
        else frozenset()
        if chosen
        else named_seasons(title)
    )
    release = _spaced(release)
    seasons = named_seasons(release)
    asked = _name(_cut(title, current_year))
    known = [n for text in work.names if (n := _name(text)) is not None] if work else []
    # Певні у творі: запит дослівно його називає й не суперечить йому роком.
    sure = work is not None and (
        chosen
        or (
            asked is not None
            and any(_same(asked, name) for name in known)
            and (
                work.kind == "tv"
                or query_year in (None, work.year)
                or work.year is None
            )
        )
    )

    allowed = work.seasons if sure and work and work.seasons else None
    if wanted_seasons:
        allowed = wanted_seasons if allowed is None else allowed & wanted_seasons
    wrong_season = bool(seasons) and allowed is not None and not seasons & allowed

    film = sure and work is not None and work.kind == "movie"
    year = query_year
    if year is None and film and work is not None:
        year = work.year
    wrong_year = (
        work is not None
        and year is not None
        and not _fits_year(release, year, current_year)
    )

    if wrong_season or wrong_year:
        return "other"
    if work is None:
        return "doubt"
    fit = _by_name(release, current_year, asked, known, sure)
    if film and (seasons or title_episodes(release) is not None):
        # Серіал з назвою фільму — не певно; з іншою назвою — не той твір.
        return "doubt" if fit == "match" else "other"
    return fit if sure or fit == "other" else "doubt"
