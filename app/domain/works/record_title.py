"""Назви, рік і ознака серіалу з назви запису старої історії (чиста функція).

Замість назви твору там часто назва роздачі: «UA / EN [2010, …]», «Name.S01.2026.1080p», «Назва 4K.mkv».
"""

import re
from dataclasses import dataclass

_YEAR = r"(?:19|20)\d\d"
_QUALITY = (
    r"\d{3,4}[pi]|4k|uhd|hdr|web[- .]?dl(?:rip)?|web[- .]?rip|bd[- .]?rip|br[- .]?rip|"
    r"(?:bd[- .]?)?remux|blu[- .]?ray|hd[- .]?rip|hdtv(?:rip)?|dvd[- .]?(?:rip|5|9)|"
    r"(?:sat|tv|cam)[- .]?rip|x26[45]|h[ .]?26[45]|hevc"
)
_SEASON = (
    r"s\d{1,2}(?: ?e\d{1,3})?|(?:сезон\w*|season)\s*\d+|\d{1,2}(?:-й)?\s*сезон\w*|"
    r"(?:серії|серии|серія|серия)\s*\d+"
)
# Перше з цього (не на самому початку) вже не назва твору.
_AFTER_NAME = re.compile(
    rf"(?<!\w)(?:{_QUALITY}|{_SEASON})(?!\w)"
    rf"|\((?=\s*(?:{_YEAR}(?!\d)|(?:{_QUALITY}|{_SEASON})(?!\w)))"
    r"|\[|\s·\s",
    re.IGNORECASE,
)
_SERIES = re.compile(rf"(?<!\w)(?:{_SEASON})(?!\w)", re.IGNORECASE)
# Розширення файла: в кінці назви чи перед дописаним роком «(2009)».
_EXTENSION = re.compile(
    r"\.(?:mkv|mp4|m4v|avi|ts|m2ts|mov|wmv|mpe?g|webm|iso)(?=$|\s*\()", re.IGNORECASE
)
_APPENDED_YEAR = re.compile(rf"\s*\({_YEAR}\)\s*$")
_BRACKET_YEAR = re.compile(rf"[(\[]\s*({_YEAR})(?![\dxхpi])")  # не «1920x1080»
_LAST_YEAR = re.compile(rf"\s({_YEAR})$")
_ANY_YEAR = re.compile(rf"(?<!\w)({_YEAR})(?!\w)")
_EDGES = " -–—/|·,:"
_ACRONYM = re.compile(r"(?:\w\.){2,}")  # «S.W.A.T.» — крапки тут частина назви


@dataclass(frozen=True, slots=True)
class RecordTitle:
    """`names` — назви твору в порядку запису; `series` — у назві є сезон чи серії."""

    names: tuple[str, ...]
    year: int | None = None
    series: bool = False


def read_record_title(title: str) -> RecordTitle:
    """Рік — у дужках; інакше останній перед позначками роздачі чи перший серед них.

    Число в самій назві («Name 2099») лишається назвою: без позначок після нього це не рік.
    """
    text = _EXTENSION.sub("", title).strip()
    bare = _APPENDED_YEAR.sub("", text)
    if " " not in bare and not _ACRONYM.fullmatch(bare):  # файл: слова через крапки
        text = re.sub(r"[._]+", " ", text)
    cut = next((m.start() for m in _AFTER_NAME.finditer(text) if m.start() > 0), None)
    head = text[:cut].strip(_EDGES)
    year = None
    if bracketed := _BRACKET_YEAR.search(text):
        year = int(bracketed[1])
    elif cut is not None:
        if last := _LAST_YEAR.search(head):
            year, head = int(last[1]), head[: last.start()]
        elif later := _ANY_YEAR.search(text, cut):
            year = int(later[1])
    names = (part.strip(_EDGES) for part in re.split(r"\s+[/|]\s+", head))
    return RecordTitle(tuple(filter(None, names)), year, bool(_SERIES.search(text)))
