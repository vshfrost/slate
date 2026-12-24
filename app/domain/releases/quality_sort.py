"""Порядок видачі за якістю і вибір ⭐ / 📀 (чисті функції без мережі й запису)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from domain.releases.chain_profile import ChainConfig, effective_hdr
from domain.releases.release_parse import ParsedRelease
from domain.settings.values import DEFAULT_MIN_QUALITY

_HDR = {"Dolby Vision": 3, "HDR10+": 2, "HDR10": 1}  # решта (SDR) = 0
_RES = {"2160p": 3, "1080p": 2, "720p": 1}
_SOURCE = {"remux": 2, "web-dl": 1}
_OK = ("🟢", "🟡")


@dataclass(frozen=True, slots=True)
class RankedRow:
    release: ParsedRelease
    seeders: int
    size: int


class Advised(Protocol):
    """Рядок видачі з порадою (🟢/🟡/🔴/🔵 на початку) і джерелом."""

    @property
    def advice(self) -> str: ...

    @property
    def source(self) -> str: ...


def quality_key(
    row: RankedRow, cfg: ChainConfig
) -> tuple[int, int, int, bool, int, int]:
    """Ключ сортування (від більшого до меншого): ефективний HDR, роздільність, джерело, UA, сідери, розмір.

    У режимі `prefer == "bitrate"` ефективний HDR і джерело міняються місцями.
    """
    hdr = _HDR.get(effective_hdr(row.release, cfg).hdr, 0)
    res = _RES.get(row.release.res, 0)
    source = _SOURCE.get(row.release.source, 0)
    first, third = (source, hdr) if cfg.prefer == "bitrate" else (hdr, source)
    return (first, res, third, row.release.ua_audio, row.seeders, row.size)


def sort_by_quality[T: RankedRow](rows: Sequence[T], cfg: ChainConfig) -> list[T]:
    """Найкращі першими; за повної нічиєї зберігається вхідний порядок."""
    return sorted(rows, key=lambda row: quality_key(row, cfg), reverse=True)


_MIN_RES = {"4K": 3, "1080p": 2, "720p": 1}


class Graded(Protocol):
    @property
    def res(self) -> str: ...

    @property
    def source(self) -> str: ...


def reaches(res: str, min_quality: str) -> bool:
    """Роздільність не нижча за найнижчу якість; невідома («other») — ніколи."""
    return _RES.get(res, 0) >= _MIN_RES[min_quality]


def is_wanted(row: Graded, min_quality: str, screeners: bool) -> bool:
    """Роздача варта перевірки й показу: не нижча за найнижчу якість, а екранка — лише коли їх дозволено."""
    return reaches(row.res, min_quality) and (screeners or row.source != "cam")


def is_quality(star: Graded | None, min_quality: str = DEFAULT_MIN_QUALITY) -> bool:
    """⭐ є, не екранка й не нижча за найнижчу якість — поріг «якісної роздачі», спільний з листом очікування."""
    return star is not None and star.source != "cam" and reaches(star.res, min_quality)


def best_picks[T: Advised](picks: Sequence[T]) -> tuple[T | None, T | None]:
    """(⭐, 📀): ⭐ — перший рядок із 🟢/🟡; 📀 — перший такий Remux, якщо ⭐ не Remux."""
    good = [p for p in picks if p.advice.startswith(_OK)]
    star = good[0] if good else None
    disc = next((p for p in good if p.source == "remux"), None)
    return star, None if star is None or star.source == "remux" else disc
