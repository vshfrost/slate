"""Мови озвучення, прямо названі в назві роздачі: чи варто перевіряти файл. Чиста функція без мережі й запису."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

_I = re.IGNORECASE
# Назва мови починається зі слова чи після кількості доріжок (`2xUkr`, `2хУкр`; друга `х` — кирилична).
_START = r"(?:\b|(?<=\d[xх]))"
# Мова → як її називають у назвах роздач (коди ISO 639-1, як у налаштуванні).
_NAMES: dict[str, re.Pattern[str]] = {
    code: re.compile(re.sub(r"(^|\|)\\b", lambda m: m[1] + _START, pattern), _I)
    for code, pattern in {
        "uk": r"\bukr|\bукр(?!аин)",
        "ru": r"\brus(?:sian)?\b|\bрус(?:ск\w*)?\b",
        "en": r"\beng(?:lish)?\b|\bангл\w*",
        "fr": r"\b(?:true)?french\b|\bfre\b|\bfra\b|\bvf[fq]\b",
        "de": r"\bgerman\b|\bger\b|\bdeu\b|\bdeutsch\b",
        "es": r"\bspanish\b|\bspa\b|\bcastellano\b|\blatino\b",
        "it": r"\bitalian\b|\bita\b",
        "pt": r"\bportuguese\b",
        "pl": r"\bpolish\b|\bpol\b",
        "cs": r"\bczech\b",
        "tr": r"\bturkish\b",
        "ja": r"\bjapanese\b|\bjpn\b",
        "ko": r"\bkorean\b|\bkor\b",
        "zh": r"\bchinese\b|\bmandarin\b|\bcantonese\b",
        "hi": r"\bhindi\b",
        "nl": r"\bdutch\b",
    }.items()
}
_DUBBING = re.compile(
    r"\bдубл", _I
)  # «Дубляж», «Дубльований»: в українських роздачах це українське озвучення
_MULTI = re.compile(r"\b(?:multi\w*|dual\w*)\b", _I)
_SUBS = re.compile(
    r"\b(?:sub|subs|subtitles?|vostfr)\b[^|\[\]()]*", _I
)  # субтитри — не озвучення
# Мови названо після року чи якості; до них стоїть назва твору («The English Patient»).
_ANCHOR = re.compile(
    r"\b(?:(?:19|20)\d\d|2160p|1080p|720p|4k|web-?dl|web-?rip|bdrip|bdremux|remux|hdtv)\b",
    _I,
)


@dataclass(frozen=True, slots=True)
class NamedLanguages:
    """`languages` — коди ISO 639-1 у порядку назви; `multi` — є позначка кількох мов (`MULTi`, `Dual`)."""

    languages: tuple[str, ...]
    multi: bool


def named_languages(title: str) -> NamedLanguages:
    """Мови, прямо названі в назві роздачі після року чи якості; без них — нічого."""
    anchor = _ANCHOR.search(title)
    if anchor is None:
        return NamedLanguages((), False)
    tail = _SUBS.sub("", title[anchor.start() :])
    found = sorted(
        (match.start(), code)
        for code, pattern in _NAMES.items()
        if (match := pattern.search(tail))
    )
    return NamedLanguages(tuple(code for _, code in found), bool(_MULTI.search(tail)))


def worth_checking(title: str, languages: Sequence[str]) -> bool:
    """Файл перевіряємо, хоч одна мова зі списку названа в назві чи назва не каже всього (мов не названо, `MULTi`)."""
    named = named_languages(title)
    if named.multi or not named.languages:
        return True
    return any(code in languages for code in named.languages)


def listed_languages(title: str, languages: Sequence[str]) -> tuple[str, ...]:
    """Мови зі списку, прямо названі в назві; порожньо — назва не каже, якою мовою роздача (мов не названо, `MULTi`)."""
    named = named_languages(title)
    if named.multi:
        return ()
    return tuple(code for code in named.languages if code in languages)


def track_title_languages(title: str) -> tuple[str, ...]:
    """Мови, названі в назві аудіодоріжки («Ukrainian», «Дубляж»), у порядку назви; без прив'язки до року чи якості."""
    found = sorted(
        (match.start(), code)
        for code, pattern in _NAMES.items()
        if (match := pattern.search(title))
    )
    codes = [code for _, code in found]
    if "uk" not in codes and _DUBBING.search(title):
        codes.append("uk")
    return tuple(codes)
