"""Лист очікування: коли повідомляти про тайтл і які роздачі показати (чиста функція, без мережі й запису).

Вхід — роздачі пошуку (вже в порядку quality_sort.quality_key) і результати перевірки файлів
`checked` = {id: вердикт перевірки}. Нічого не викликає й не пише.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from domain.releases.chain_profile import ChainConfig, effective_hdr
from domain.releases.quality_sort import (
    RankedRow,
    best_picks,
    is_wanted,
    quality_key,
)
from domain.releases.release_parse import ParsedRelease, Source
from domain.releases.seasons import season_of
from domain.releases.stream_title import (
    SEASON_RANGE,
    StreamRow,
    WorkNames,
    build_title,
)
from domain.settings.values import DEFAULT_MIN_QUALITY

type FileVerdict = Literal["stream_ok", "remux", "better_release", "unknown"]

STREAM_OK: FileVerdict = "stream_ok"
REMUX: FileVerdict = "remux"
BETTER_RELEASE: FileVerdict = "better_release"
UNKNOWN: FileVerdict = "unknown"

MAX_CHECKS = 3  # скільки файлів перевіряємо за тайтл
_GREEN = "🟢"


@dataclass(frozen=True, slots=True)
class WaitPick:
    """Рядок видачі: розібрана назва, порада порадника (🟢/🟡/🔴/🔵 на початку) і сіди (`None` — невідомо)."""

    id: str
    title: str
    year: str
    release: ParsedRelease
    advice: str
    seeders: int | None
    lang: str
    size: int = 0

    @property
    def source(self) -> Source:
        return self.release.source


@dataclass(frozen=True, slots=True)
class Decision:
    notify: bool
    reason: str = ""
    offers: list[tuple[str, WaitPick]] = field(
        default_factory=list
    )  # (іконка, роздача) у порядку показу
    key: list[int] | None = (
        None  # що зберегти в `notified` після відправки (JSON-сумісний список)
    )


def _key(pick: WaitPick, cfg: ChainConfig) -> list[int]:
    """quality_key без сідерів і розміру: ріст сідів — не покращення якості.

    Попереду 1 для звичайної роздачі й 0 для екранки: звичайна завжди краща за екранку.
    """
    base = quality_key(RankedRow(pick.release, 0, 0), cfg)[:-2]
    return [int(pick.source != "cam"), *(int(part) for part in base)]


def _in_season(title: str, season: int) -> bool:
    m = SEASON_RANGE.search(title)
    if m:
        first, last = int(m[1] or m[3]), int(m[2] or m[4])
        if last > first:
            return first <= season <= last
    return season_of(title) == season


def season_picks(picks: Sequence[WaitPick], season: int | None) -> list[WaitPick]:
    """Фільм (season=None) — усі роздачі; серіал — лише з потрібним сезоном (пакет S01–S03 підходить кожному)."""
    if season is None:
        return list(picks)
    return [p for p in picks if _in_season(p.title, season)]


def eligible(
    picks: Sequence[WaitPick],
    season: int | None,
    min_quality: str = DEFAULT_MIN_QUALITY,
    screeners: bool = False,
) -> list[WaitPick]:
    """Роздачі, які лист бере до уваги: потрібного сезону, не нижчі за найнижчу якість.

    Екранки — лише коли їх дозволено й звичайної придатної роздачі нема.
    """
    suited = [
        p
        for p in season_picks(picks, season)
        if is_wanted(p.release, min_quality, screeners)
    ]
    regular = [p for p in suited if p.source != "cam"]
    return regular if best_picks(regular)[0] is not None else suited


def _ok(pick: WaitPick, checked: Mapping[str, FileVerdict]) -> bool:
    return checked.get(pick.id) == STREAM_OK


def _green(pick: WaitPick) -> bool:
    return pick.advice.startswith(_GREEN)


def _distinct(star: WaitPick | None, disc: WaitPick | None) -> list[WaitPick]:
    if star is None:
        return []
    return [star] if disc is None or disc.id == star.id else [star, disc]


def decide(  # noqa: PLR0913, PLR0917 — найнижча якість і екранки йдуть із бази окремо від сезону
    picks: Sequence[WaitPick],
    cfg: ChainConfig,
    notified: Sequence[int] | None,
    season: int | None = None,
    checked: Mapping[str, FileVerdict] | None = None,
    min_quality: str = DEFAULT_MIN_QUALITY,
    screeners: bool = False,
) -> Decision:
    """Чи слати повідомлення і що в ньому показати.

    Перше (notified порожній): є ⭐ не нижча за найнижчу якість; екранка — лише коли їх дозволено
    й звичайної ⭐ нема. Далі: ключ ⭐ чи 📀 строго кращий за збережений; звичайна роздача після екранки — краща.
    """
    checked = checked or {}
    pool = eligible(picks, season, min_quality, screeners)
    star, disc = best_picks(pool)
    if star is None:
        return Decision(notify=False, reason="немає ⭐")
    mains = _distinct(star, disc)
    key = max(_key(p, cfg) for p in mains)
    if notified:
        # Збережений до появи екранок ключ — завжди звичайної роздачі.
        saved = list(notified) if len(notified) == len(key) else [1, *notified]
        if key <= saved:
            return Decision(notify=False, reason="якість не краща за вже надіслану")

    offers = [("⭐", p) if p is star else ("📀", p) for p in mains]
    if not any(_green(p) and _ok(p, checked) for p in mains):
        shown = {p.id for p in mains}
        green = next(
            (p for p in pool if p.id not in shown and _green(p) and _ok(p, checked)),
            None,
        )
        if green is not None:
            offers.append(("🟢", green))
    return Decision(notify=True, offers=offers, key=key)


def next_checks(
    picks: Sequence[WaitPick],
    checked: Mapping[str, FileVerdict],
    season: int | None = None,
    min_quality: str = DEFAULT_MIN_QUALITY,
    screeners: bool = False,
) -> list[str]:
    """id роздач, файли яких ще треба перевірити: ⭐ → 📀 → наступні 🟢; разом з уже перевіреними не більше 3.

    🟢-кандидатів немає, якщо ⭐ чи 📀 уже має 🟢 і «стрім ок».
    """
    pool = eligible(picks, season, min_quality, screeners)
    mains = _distinct(*best_picks(pool))
    order = list(mains)
    if not any(_green(p) and _ok(p, checked) for p in mains):
        shown = {p.id for p in mains}
        order += [p for p in pool if p.id not in shown and _green(p)]
    return [p.id for p in order[:MAX_CHECKS] if p.id not in checked]


def pick_line(
    pick: WaitPick, icon: str, names: WorkNames | None, cfg: ChainConfig
) -> str:
    """«⭐ Назва як на TorrServer · сіди 50 · UA»."""
    row = StreamRow(
        pick.title,
        pick.year,
        pick.release.res,
        pick.release.source,
        pick.release.ua_audio,
    )
    title = build_title(row, names, effective_hdr(pick.release, cfg).hdr)
    seeders = "?" if pick.seeders is None else pick.seeders
    screener = " · екранка" if pick.source == "cam" else ""
    return f"{icon} {title}{screener} · сіди {seeders} · {pick.lang}"


# (1 — звичайна роздача, 0 — екранка; роздільність; HDR; джерело): що більше, то якісніше.
type Quality = tuple[int, int, int, int]


def in_season(title: str, season: int | None) -> bool:
    """Фільм (`season=None`) — підходить будь-яка роздача; серіал — лише з потрібним сезоном (пакет S01–S03 підходить кожному)."""
    raise NotImplementedError


def quality_of(rank: tuple[int, int, int], *, screener: bool) -> Quality:
    """Якість ▶️ мови з порядку якості пошуку (`quality_rank`): екранка завжди нижча за звичайну роздачу."""
    raise NotImplementedError


def legacy_quality(notified: Sequence[int], prefer: str) -> Quality | None:
    """Якість зі старого ключа `notified` (один на весь тайтл, без мови); `None` — ключ не читається."""
    raise NotImplementedError


def improved(
    found: Mapping[str, Quality],
    saved: Mapping[str, Quality],
    legacy: Quality | None = None,
) -> list[str]:
    """Мови, чия знайдена якість строго краща за надіслану (у порядку `found`).

    Мова без надісланої якості порівнюється зі старим ключем `legacy`, а без нього — завжди нова.
    """
    raise NotImplementedError
