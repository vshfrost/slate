"""Чи файли роздачі — того твору, який вибрано (чисті функції без мережі й запису)."""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

from domain.releases.library import episode_season
from domain.search.releases import split_year
from domain.search.relevance import Work, judge, named_seasons, title_variants

type Outcome = Literal["match", "silent", "other_title", "other_season"]

_I = re.IGNORECASE
_EXTENSION = re.compile(r"\.[a-z0-9]{2,4}$", _I)
# «[group] », «www.site.org - » — не назва твору.
_PREFIX = re.compile(r"^(?:\s*\[[^\]]*\]|\s*www\.\S+\s*-)+\s*", _I)
_NUMBERED = re.compile(r"^\d{1,3}\s*[.)_-]\s*(?=\D)")  # «03. Назва серії»
_SEASON_MARK = re.compile(
    r"\bS\d{1,2}(?:\s*E\d{1,3})?(?![\da-z])|\b\d{1,2}x\d{2}\b"
    r"|(?:\b\d{1,2}\s*-?[иі]?й?\s*)?(?:сезон|season)"
    r"| - \d{1,4}(?=\s*(?:$|[\[(]))",  # аніме: «Назва - 05 [1080p]»
    _I,
)
_YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?![\dpi])")
# Для серіалу не годиться: так само виглядає «Назва серії 1080p».
_QUALITY = re.compile(
    r"\b(?:2160p|1080[pi]|720p|480p|4k|uhd|web-?dl|web-?rip|bdrip|brrip|bdremux|remux"
    r"|hdtv|blu-?ray|dvdrip|hdrip)\b",
    _I,
)
_GENERIC = frozenset(
    [
        "movie",
        "film",
        "video",
        "episode",
        "ep",
        "серія",
        "серия",
        "эпизод",
        "season",
        "сезон",
        "disc",
        "disk",
        "cd",
        "dvd",
        "sample",
        "trailer",
        "title",
        "track",
        "part",
        "vts",
        "фільм",
        "фильм",
    ]
)
_ARTICLE = re.compile(r"^(?:the|a|an)\s+", _I)
_SUBTITLE = re.compile(r":\s+|\s+[-–—]\s+")
# Два звичні способи писати кирилицю латиницею: український і російський.
_LATIN = [
    str.maketrans(
        dict(
            zip(
                "абвгґдеєжзиіїйклмнопрстуфхцчшщьъыэюяё",
                letters.split(","),
                strict=True,
            )
        )
    )
    for letters in (
        "a,b,v,h,g,d,e,ie,zh,z,y,i,i,i,k,l,m,n,o,p,r,s,t,u,f,kh,ts,ch,sh,shch,,,y,e,iu,ia,e",
        "a,b,v,g,g,d,e,e,zh,z,i,i,i,y,k,l,m,n,o,p,r,s,t,u,f,kh,ts,ch,sh,sch,,,y,e,yu,ya,yo",
    )
]
_INITIALS_FROM = 3  # слів у назві, з яких пишуть ініціали
_GLUED_PART = re.compile(r"(?<=[^\W\d_]{3})(?=[2-9]\b)")  # «Dune2»
_CYRILLIC = re.compile(r"[а-яіїєґё]", _I)


@dataclass(frozen=True, slots=True)
class FilesVerdict:
    """`silent` — назви файлів нічого не кажуть; `found` — файли, що говорять про інше."""

    outcome: Outcome
    found: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Chosen:
    """Що людина вибрала: запит, назва роздачі й твір каталогу."""

    query: str
    release: str
    work: Work | None  # None — каталог твору не знає чи мовчить
    doubt: bool = False  # не певно, що роздача того твору: бачили її власну назву


@dataclass(frozen=True, slots=True)
class _Title:
    """Назва твору, прочитана з файлу чи теки торента."""

    text: str
    year: int | None
    source: str  # як вона називається в торенті


def _title(segment: str, *, film: bool) -> _Title | None:
    """`None` — назва нічого не каже: «movie», «01», «S01E01 - Назва серії»."""
    text = _PREFIX.sub("", _EXTENSION.sub("", segment))
    if _NUMBERED.match(text):
        return None
    text = " ".join(text.replace(".", " ").replace("_", " ").split())
    text = _GLUED_PART.sub(" ", text)
    marks = [m.start() for m in (_SEASON_MARK.search(text),) if m]
    if film and (quality := _QUALITY.search(text)):
        marks.append(quality.start())
    # Останній рік: «1917 2019» — це фільм «1917».
    years = [m for m in _YEAR.finditer(text) if m.start() > 0]
    year = None
    if years:
        marks.append(years[-1].start())
        year = int(years[-1][0])
    if not marks:
        return None
    name = text[: min(marks)].strip(" -_,:([")
    words = re.findall(r"[^\W\d_]+", name.casefold())
    if not words or all(word in _GENERIC for word in words):
        return None
    return _Title(_ARTICLE.sub("", name), year, segment)


def _read(path: str, *, film: bool) -> _Title | None:
    """З назви файлу, а коли вона мовчить — з теки торента."""
    *folders, name = path.split("/")
    found = _title(name, film=film)
    if found is None and folders:
        found = _title(folders[0], film=film)
    return found


def _seasons(path: str) -> frozenset[int]:
    """Сезон файлу за його назвою чи найближчою текою; 0 — спецвипуски, не рахуються."""
    *folders, name = path.split("/")
    season = episode_season(name)
    found = frozenset() if season is None else frozenset({season})
    for folder in reversed(folders):
        if found:
            break
        found = named_seasons(folder.replace(".", " ").replace("_", " "))
    return found - {0}


def _cyrillic(text: str) -> bool | None:
    """Абетка назви; `None` — у ній самі цифри."""
    if not any(char.isalpha() for char in text):
        return None
    return _CYRILLIC.search(text) is not None


def _spellings(names: Iterable[str]) -> tuple[str, ...]:
    """Назви твору так, як їх пишуть у файлах: без артикля, підзаголовок, ініціали, латиницею.

    Злиту цифру додатково відокремлено, як у `_title`: «Rec2» — ще й «Rec 2».
    """
    found: list[str] = []
    for name in names:
        words = re.findall(r"\w+", name)
        if len(words) >= _INITIALS_FROM:
            found.append("".join(word[0] for word in words))  # «TLOU»
        for text in (name, *_SUBTITLE.split(name)[1:]):
            bare = _ARTICLE.sub("", text)
            found.append(bare)
            if _CYRILLIC.search(bare):
                found += [bare.casefold().translate(table) for table in _LATIN]
    found += [_GLUED_PART.sub(" ", spelling) for spelling in found]
    return tuple(dict.fromkeys(found))


def check_files(
    paths: Sequence[str], chosen: Chosen, *, current_year: int
) -> FilesVerdict:
    """Інша назва — коли жоден файл із назвою не годиться; інший сезон — коли жоден із потрібних."""
    work = chosen.work
    query_year = split_year(chosen.query, current_year)[1]
    if work is not None:
        film = work.kind == "movie"
    else:
        film = not named_seasons(chosen.release)
    names = list(work.names) if work else []
    if work is None or chosen.doubt:
        names += title_variants(chosen.release, current_year)
    year = work.year if work else None
    # Сезони звіряються окремо: тут лише назва й рік.
    known = Work(kind="movie" if film else "tv", names=_spellings(names), year=year)
    expected_year = query_year or year
    # Без каталогу перекладу не знаємо: «Dune» проти «Дюна» — не «явно інше».
    alphabets = None if work else {_cyrillic(n) for n in [*names, chosen.query]}

    named: list[_Title] = []
    fits = False
    query = _GLUED_PART.sub(" ", chosen.query)  # «Rec2» у запиті — як у файлі
    for path in paths:
        read = _read(path, film=film)
        if read is None or (
            alphabets is not None and _cyrillic(read.text) not in alphabets
        ):
            continue
        named.append(read)
        text = read.text
        if film and read.year is not None:
            # Рік фестивалю й прокату відрізняється на один.
            near = expected_year and abs(read.year - expected_year) <= 1
            text = f"{text} {expected_year if near else read.year}"
        verdict = judge(text, query=query, work=known, current_year=current_year)
        fits = fits or verdict != "other"
    if named and not fits:
        return FilesVerdict(
            "other_title", tuple(dict.fromkeys(t.source for t in named))
        )

    wanted = named_seasons(chosen.query) or named_seasons(chosen.release)
    if not wanted and work is not None and work.kind == "tv":
        wanted = work.seasons
    seasons = {path: found for path in paths if (found := _seasons(path))}
    if wanted and seasons and not any(found & wanted for found in seasons.values()):
        return FilesVerdict(
            "other_season", tuple(path.rsplit("/", 1)[-1] for path in seasons)
        )
    return FilesVerdict("match" if named else "silent")
