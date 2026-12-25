"""Рядки й записи пошуку для юніт-тестів вибору, зупинки й тексту видачі."""

from datetime import UTC, datetime
from uuid import UUID

from application.ports.searches import SearchRecord, SearchRow
from application.search import replies
from domain.releases.file_check import Verdict

GB = 1024**3
OK = "✅ стрім ок"
STREAMS = "🟢 стрім"
TOO_SLOW = "🔵 скачати ~5 год"
NO_DATA = "🔵 скачати (мало даних)"
TOO_FEW = "🔴 не брати (мало сідерів)"


def checked(
    *,
    res: str = "1080p",
    hdr: str = "SDR",
    source: str = "web-dl",
    advice: str = STREAMS,
    langs: str = "ukr",
    title: str = "Dune",
) -> SearchRow:
    """Перевірений файл; `advice` без «стрім» дає роздачу лише для скачування."""
    return SearchRow(
        title=title,
        link="x",
        indexer="Toloka",
        size=10 * GB,
        seeders=50,
        res=res,
        source=source,
        hdr=hdr,
        ua=True,
        advice=advice,
        check=OK,
        langs=langs,
    )


def pending(
    *,
    res: str = "2160p",
    hdr: str = "SDR",
    source: str = "web-dl",
    advice: str = STREAMS,
    title: str = "Dune 2021 2160p WEB-DL Ukr",
) -> SearchRow:
    """Ще не перевірена роздача: мови відомі лише з назви."""
    return SearchRow(
        title=title,
        link="y",
        indexer="Toloka",
        size=10 * GB,
        seeders=50,
        res=res,
        source=source,
        hdr=hdr,
        ua=False,
        advice=advice,
    )


def unread(
    *,
    res: str = "2160p",
    seeders: int = 50,
    advice: str = STREAMS,
    title: str = "Dune 2021 2160p WEB-DL Ukr",
    link: str = "z",
) -> SearchRow:
    """Роздача, файл якої не вдалося прочитати: висновок «не вдалося перевірити», мов нема."""
    return SearchRow(
        title=title,
        link=link,
        indexer="Toloka",
        size=10 * GB,
        seeders=seeders,
        res=res,
        source="web-dl",
        hdr="SDR",
        ua=False,
        advice=advice,
        check=replies.short_verdict(Verdict.UNKNOWN),
        unwanted=True,
        unread=True,
    )


def record(*rows: SearchRow, languages: tuple[str, ...] = ("uk",)) -> SearchRecord:
    return SearchRecord(
        id=UUID(int=1),
        query="Dune",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        message_id="",
        rows=rows,
        rated=True,
        languages=languages,
        space_left=100 * GB,
        space_counted=True,
    )
