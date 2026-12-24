"""Вибір для кожної мови: що стрімити (▶️) і що варто скачати (⬇️). Чисті функції без мережі й запису."""

from collections.abc import Sequence
from dataclasses import dataclass

from domain.settings.values import DEFAULT_LANGUAGES

# Код мови з доріжки файлу → (канонічний код, назва групи). Порядок — порядок показу першими.
_NAMES = {
    "ukr": "Українською",
    "rus": "Російською",
    "spa": "Іспанською",
    "eng": "Англійською",
    "fra": "Французькою",
    "deu": "Німецькою",
    "ita": "Італійською",
    "por": "Португальською",
    "pol": "Польською",
    "ces": "Чеською",
    "tur": "Турецькою",
    "jpn": "Японською",
    "kor": "Корейською",
    "zho": "Китайською",
}
_FIRST = ("ukr", "rus", "spa", "eng")
# Двобуквені й альтернативні трибуквені коди ISO 639 → канонічний.
_ALIASES = {
    "uk": "ukr",
    "ru": "rus",
    "es": "spa",
    "en": "eng",
    "fr": "fra",
    "fre": "fra",
    "de": "deu",
    "ger": "deu",
    "it": "ita",
    "pt": "por",
    "pl": "pol",
    "cs": "ces",
    "cze": "ces",
    "tr": "tur",
    "ja": "jpn",
    "ko": "kor",
    "zh": "zho",
    "chi": "zho",
}
_NO_LANGUAGE = ("", "und", "zxx", "mul", "mis")


@dataclass(frozen=True, slots=True)
class Candidate:
    """Роздача для вибору: мови доріжок і чи годиться для стріму й для скачування."""

    languages: tuple[str, ...]
    streamable: bool
    downloadable: bool
    quality: tuple[int, ...] = ()  # що більше, то якісніше: HDR, роздільність, джерело


@dataclass(frozen=True, slots=True)
class Group:
    """Вибір для однієї мови: індекси роздач у вхідному списку; `None` — нема."""

    language: str
    stream: int | None
    download: int | None


def canonical(code: str) -> str | None:
    """Канонічний код мови з тега доріжки; `None` — мова не вказана."""
    code = code.strip().lower()
    if code in _NO_LANGUAGE:
        return None
    return _ALIASES.get(code, code)


ORIGINAL_HEADING = "Мовою оригіналу"


def heading(language: str, original: str | None = None) -> str:
    """Назва групи: «Українською»; невідому мову називаємо її кодом.

    `original` — мова, якою знято фільм: її група називається «Мовою оригіналу».
    """
    if original is not None and language == canonical(original):
        return ORIGINAL_HEADING
    return _NAMES.get(language, f"Мовою «{language}»")


def language_groups(
    candidates: Sequence[Candidate], languages: Sequence[str] = DEFAULT_LANGUAGES
) -> list[Group]:
    """Групи за мовами; `candidates` — найякісніші першими.

    ▶️ — перша придатна для стріму роздача мови. ⬇️ — перша придатна для скачування,
    але лише коли вона якісніша за ▶️ (за `quality`, не за місцем у списку) або ▶️ нема.
    Мова без жодної з двох не потрапляє.
    Спершу українська, російська, іспанська, англійська, далі — за появою у списку.
    """
    seen: dict[str, None] = {}
    for candidate in candidates:
        for code in candidate.languages:
            if (language := canonical(code)) is not None:
                seen[language] = None
    first = [language for language in _FIRST if language in seen]
    ordered = first + [language for language in seen if language not in first]

    groups = []
    for language in ordered:
        mine = [
            index
            for index, candidate in enumerate(candidates)
            if language in {canonical(code) for code in candidate.languages}
        ]
        stream = next((i for i in mine if candidates[i].streamable), None)
        best = next((i for i in mine if candidates[i].downloadable), None)
        better = best is not None and (
            stream is None or candidates[best].quality > candidates[stream].quality
        )
        download = best if better else None
        if stream is not None or download is not None:
            groups.append(Group(language, stream, download))
    return groups
