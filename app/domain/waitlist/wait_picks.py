"""Лист очікування: коли повідомляти про тайтл і які роздачі показати (чиста функція, без мережі й запису).

Вхід — роздачі пошуку (вже в порядку quality_sort.quality_key) і результати перевірки файлів
`checked` = {id: вердикт перевірки}. Нічого не викликає й не пише.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from domain.releases.chain_profile import ChainConfig
from domain.releases.release_parse import ParsedRelease, Source
from domain.releases.stream_title import WorkNames

type FileVerdict = Literal["stream_ok", "remux", "better_release", "unknown"]

STREAM_OK: FileVerdict = "stream_ok"
REMUX: FileVerdict = "remux"
BETTER_RELEASE: FileVerdict = "better_release"
UNKNOWN: FileVerdict = "unknown"

MIN_RES = ("1080p", "2160p")  # поріг першого повідомлення
MAX_CHECKS = 3  # скільки файлів перевіряємо за тайтл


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


def season_picks(picks: Sequence[WaitPick], season: int | None) -> list[WaitPick]:
    return []


def decide(
    picks: Sequence[WaitPick],
    cfg: ChainConfig,
    notified: Sequence[int] | None,
    season: int | None = None,
    checked: Mapping[str, FileVerdict] | None = None,
) -> Decision:
    return Decision(True, "", [], [])


def next_checks(
    picks: Sequence[WaitPick],
    checked: Mapping[str, FileVerdict],
    season: int | None = None,
) -> list[str]:
    return ["?"]


def pick_line(
    pick: WaitPick, icon: str, names: WorkNames | None, cfg: ChainConfig
) -> str:
    return ""
