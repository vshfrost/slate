"""Лист очікування: коли повідомляти про тайтл і які роздачі показати (чиста функція, без мережі й запису).

Вхід — роздачі пошуку (вже в порядку quality_sort.quality_key) і результати перевірки файлів
`checked` = {id: вердикт перевірки}. Нічого не викликає й не пише.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from domain.releases.chain_profile import ChainConfig, effective_hdr
from domain.releases.quality_sort import RankedRow, best_picks, quality_key
from domain.releases.release_parse import ParsedRelease, Source
from domain.releases.seasons import season_of
from domain.releases.stream_title import (
    SEASON_RANGE,
    StreamRow,
    WorkNames,
    build_title,
)

type FileVerdict = Literal["stream_ok", "remux", "better_release", "unknown"]

STREAM_OK: FileVerdict = "stream_ok"
REMUX: FileVerdict = "remux"
BETTER_RELEASE: FileVerdict = "better_release"
UNKNOWN: FileVerdict = "unknown"

MIN_RES = ("1080p", "2160p")  # поріг першого повідомлення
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
    """quality_key без сідерів і розміру: ріст сідів — не покращення якості."""
    return [int(part) for part in quality_key(RankedRow(pick.release, 0, 0), cfg)[:-2]]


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


def _ok(pick: WaitPick, checked: Mapping[str, FileVerdict]) -> bool:
    return checked.get(pick.id) == STREAM_OK


def _green(pick: WaitPick) -> bool:
    return pick.advice.startswith(_GREEN)


def _distinct(star: WaitPick | None, disc: WaitPick | None) -> list[WaitPick]:
    if star is None:
        return []
    return [star] if disc is None or disc.id == star.id else [star, disc]


def decide(
    picks: Sequence[WaitPick],
    cfg: ChainConfig,
    notified: Sequence[int] | None,
    season: int | None = None,
    checked: Mapping[str, FileVerdict] | None = None,
) -> Decision:
    """Чи слати повідомлення і що в ньому показати.

    Перше (notified порожній): ⭐ є, ≥1080p, не екранка. Далі: ключ ⭐ чи 📀 строго кращий за збережений.
    """
    checked = checked or {}
    pool = season_picks(picks, season)
    star, disc = best_picks(pool)
    if star is None:
        return Decision(notify=False, reason="немає ⭐")
    mains = _distinct(star, disc)
    key = max(_key(p, cfg) for p in mains)
    if not notified:
        if star.source == "cam":
            return Decision(notify=False, reason="⭐ — екранка")
        if star.release.res not in MIN_RES:
            return Decision(notify=False, reason="⭐ нижча за 1080p")
    elif key <= list(notified):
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
) -> list[str]:
    """id роздач, файли яких ще треба перевірити: ⭐ → 📀 → наступні 🟢; разом з уже перевіреними не більше 3.

    🟢-кандидатів немає, якщо ⭐ чи 📀 уже має 🟢 і «стрім ок».
    """
    pool = season_picks(picks, season)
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
    return f"{icon} {title} · сіди {seeders} · {pick.lang}"
