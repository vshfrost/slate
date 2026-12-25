"""Які роздачі пошуку перевіряти і в якому порядку (чиста функція без мережі й запису)."""

from collections.abc import Sequence
from typing import Protocol

_RES = {"2160p": 3, "1080p": 2, "720p": 1}
_HDR = {"Dolby Vision": 3, "HDR10+": 2, "HDR10": 1}  # решта (SDR) = 0
_SOURCE = {"remux": 2, "web-dl": 1}
MIN_SEEDERS = 3  # менше — майже мертва роздача; невідома кількість (< 0) — не така


class Checkable(Protocol):
    """Рядок пошуку, як його бачить відбір перевірки."""

    @property
    def res(self) -> str: ...

    @property
    def source(self) -> str: ...

    @property
    def hdr(self) -> str: ...

    @property
    def ua(self) -> bool: ...

    @property
    def seeders(self) -> int: ...

    @property
    def title(self) -> str: ...

    @property
    def advice(self) -> str: ...


def check_order(rows: Sequence[Checkable], languages: Sequence[str] = ()) -> list[int]:
    """Номери рядків для перевірки: від найкращого до найгіршого; майже мертві пропущено.

    Роздачі з 0–2 сідерами не перевіряються, поки є інші; коли інших нема — перевіряються
    роздачі з 1–2 сідерами (з нуля — ніколи). Порядок: екранки останні, далі роздільність,
    HDR, джерело, українська озвучка, сідери. Видачі цей порядок не стосується.
    """
    alive = [i for i, row in enumerate(rows) if not 0 <= row.seeders < MIN_SEEDERS]
    chosen = alive or [i for i, row in enumerate(rows) if row.seeders > 0]
    return sorted(chosen, key=lambda i: _rank(rows[i]), reverse=True)


def _rank(row: Checkable) -> tuple[bool, int, int, int, bool, int]:
    return (
        row.source != "cam",
        _RES.get(row.res, 0),
        _HDR.get(row.hdr, 0),
        _SOURCE.get(row.source, 0),
        row.ua,
        row.seeders,
    )
