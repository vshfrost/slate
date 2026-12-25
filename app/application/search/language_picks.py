"""Вибір для кожної мови: що стрімити (▶️) і що варто скачати (⬇️). Чисті функції без мережі й запису."""

from collections.abc import Sequence
from dataclasses import dataclass

from domain.settings.values import short_language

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
    quality: tuple[int, ...] = ()  # що більше, то якісніше: роздільність, HDR, джерело
    screener: bool = False  # екранка: у групі лише коли звичайної придатної мовою нема
    oversized: bool = False  # перевірена й придатна, але не влазить у залишок


@dataclass(frozen=True, slots=True)
class Group:
    """Вибір для однієї мови: індекси роздач у вхідному списку; `None` — нема."""

    language: str
    stream: int | None
    download: int | None
    oversized: int | None = None  # краща за показані, але не влазить: рядок без номера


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
    candidates: Sequence[Candidate], languages: Sequence[str]
) -> list[Group]:
    """Групи за мовами зі списку, у його порядку; `candidates` — найякісніші першими.

    ▶️ — найякісніша за `quality` придатна для стріму роздача мови (за рівної якості — перша у списку).
    ⬇️ — така ж придатна для скачування, але лише коли вона якісніша за ▶️ або ▶️ нема.
    Екранка потрапляє, лише коли звичайної придатної роздачі цією мовою нема.
    `oversized` — найякісніша придатна роздача, що не влазить, коли її екран кращий за показані.
    Мова без жодної з двох не потрапляє; мов поза списком нема. `languages` — короткі коди ISO 639-1.
    """
    known: dict[str, str] = {}  # мова зі списку → її канонічний код
    for candidate in candidates:
        for code in candidate.languages:
            short = short_language(code)
            language = canonical(code)
            if short is not None and short in languages and language is not None:
                known.setdefault(short, language)

    groups = []
    for short in (code for code in languages if code in known):
        mine = [
            index
            for index, candidate in enumerate(candidates)
            if short in {short_language(code) for code in candidate.languages}
        ]
        for screener in (False, True):
            pool = [i for i in mine if candidates[i].screener is screener]
            stream = _best(candidates, [i for i in pool if candidates[i].streamable])
            best = _best(candidates, [i for i in pool if candidates[i].downloadable])
            if stream is not None or best is not None:
                break
        better = best is not None and (
            stream is None or candidates[best].quality > candidates[stream].quality
        )
        download = best if better else None
        oversized = _oversized(candidates, mine, (stream, download))
        if stream is not None or download is not None or oversized is not None:
            groups.append(Group(known[short], stream, download, oversized))
    return groups


def _best(candidates: Sequence[Candidate], pool: Sequence[int]) -> int | None:
    """Найякісніша роздача пулу; за рівної якості — перша."""
    return max(pool, key=lambda i: candidates[i].quality, default=None)


def _oversized(
    candidates: Sequence[Candidate], mine: Sequence[int], shown: tuple[int | None, ...]
) -> int | None:
    """Найякісніша роздача мови, що не влазить, якщо її екран кращий за показані ▶️ і ⬇️.

    Екранку не беремо; порівнюються роздільність і HDR, джерело (WEB-DL, BDRip) не рахується.
    """
    big = [i for i in mine if candidates[i].oversized and not candidates[i].screener]
    if not big:
        return None
    best = max(big, key=lambda i: candidates[i].quality)
    on_screen = [candidates[i].quality[:2] for i in shown if i is not None]
    if on_screen and candidates[best].quality[:2] <= max(on_screen):
        return None
    return best
