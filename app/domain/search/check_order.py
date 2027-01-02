"""Які роздачі пошуку перевіряти і в якому порядку (чиста функція без мережі й запису)."""

from collections.abc import Sequence
from itertools import groupby
from typing import Protocol

from domain.search.title_languages import listed_languages, worth_checking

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


def stream_estimate(advice: str) -> bool | None:
    """Що порада з пошуку каже про стрім: `True` — потягне, `False` — ні, `None` — оцінки нема (мало даних)."""
    if advice.startswith(("🟢", "🟡")) and "скачати" not in advice:
        return True
    return None if "мало даних" in advice else False


def check_order(rows: Sequence[Checkable], languages: Sequence[str] = ()) -> list[int]:
    """Номери рядків для перевірки: від найкращого до найгіршого; майже мертві пропущено.

    Роздачі з 0–2 сідерами не перевіряються, поки є інші; коли інших нема — перевіряються
    роздачі з 1–2 сідерами (з нуля — ніколи). Екранки останні; далі роздільність: усі 4K, 1080p, 720p.
    Серед 4K першими ті, що за оцінкою потягнуть стрім, решта — після них. У межах одного ступеня
    мови зі списку чергуються (роздача з кількома мовами рахується для кожної), роздачі без названої мови
    — після названих; всередині — HDR, джерело, українська озвучка, сідери. Видачі цей порядок не стосується.
    """
    alive = [i for i, row in enumerate(rows) if not 0 <= row.seeders < MIN_SEEDERS]
    chosen = alive or [i for i, row in enumerate(rows) if row.seeders > 0]
    foreign = {i for i in chosen if _foreign(rows[i], languages)}
    ranked = sorted(chosen, key=lambda i: _rank(rows[i], i in foreign), reverse=True)
    order: list[int] = []
    for _, tier in groupby(ranked, key=lambda i: _tier(rows[i], i in foreign)):
        order += _alternated(list(tier), rows, languages)
    return order


def _foreign(row: Checkable, languages: Sequence[str]) -> bool:
    """В назві названо лише мови не зі списку: файл читаємо, але після решти."""
    return bool(languages) and not worth_checking(row.title, languages)


def _tier(row: Checkable, foreign: bool) -> tuple[bool, bool, int, bool]:
    plausible = row.res == "2160p" and stream_estimate(row.advice) is True
    return (row.source != "cam", _ahead(row, foreign), _RES.get(row.res, 0), plausible)


def _ahead(row: Checkable, foreign: bool) -> bool:
    """4K, де названо потрібну мову чи жодної, читається раніше за будь-яку іншу роздачу."""
    return row.res == "2160p" and not foreign


def _alternated(
    tier: list[int], rows: Sequence[Checkable], languages: Sequence[str]
) -> list[int]:
    """Мови зі списку по колу, кожна своїм найкращим; роздачі без названої мови — в кінці."""
    named = {i: listed_languages(rows[i].title, languages) for i in tier}
    queues = [[i for i in tier if code in named[i]] for code in languages]
    taken: list[int] = []
    while any(queues):
        for queue in queues:
            while queue and queue[0] in taken:
                queue.pop(0)
            if queue:
                taken.append(queue.pop(0))
    return taken + [i for i in tier if not named[i]]


def _rank(
    row: Checkable, foreign: bool
) -> tuple[bool, bool, int, bool, bool, int, int, bool, int]:
    return (
        row.source != "cam",
        _ahead(row, foreign),
        _RES.get(row.res, 0),
        not foreign,
        row.res == "2160p" and stream_estimate(row.advice) is True,
        _HDR.get(row.hdr, 0),
        _SOURCE.get(row.source, 0),
        row.ua,
        row.seeders,
    )
