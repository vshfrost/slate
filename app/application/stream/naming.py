"""Назва, якість і звірка файлів обраної роздачі — спільні для стріму та скачування."""

from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass, replace
from typing import Any

from application.ports.media import CatalogUnavailable, TitleCatalog, WorkDetails
from application.ports.searches import SearchRecord, SearchRow
from application.search import replies as search_replies
from domain.releases.library import library_name, release_year
from domain.releases.release_parse import parse_release
from domain.releases.seasons import SEASON, title_episodes
from domain.releases.stream_title import StreamRow, WorkNames, build_title
from domain.search.file_names import Chosen, FilesVerdict, check_files
from domain.search.releases import other_language
from domain.works.work import WorkFacts

_SHOWN = 3  # файлів у поясненні відмови
_NAME = 100


def release_title(row: SearchRow, names: WorkNames, year: int | None) -> str:
    """«UA / EN · сезон · рік · якість»."""
    named = parse_release(row.title)
    return build_title(
        StreamRow(
            title=row.title,
            year=str(year or ""),
            res=named.res,
            source=named.source,
            ua_audio=row.ua,
        ),
        names,
        row.hdr,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ReleaseWork:
    names: WorkNames
    year: int | None
    work: WorkFacts  # твір для журналу; без id TMDB, коли збіг не певний


async def release_work(
    catalog: TitleCatalog, record: SearchRecord, row: SearchRow
) -> ReleaseWork:
    """Назви двома мовами, рік і твір для журналу.

    Каталог знайшов твір за запитом, а не за обраною роздачею: якщо збіг сумнівний чи тип або рік фільму
    не збігаються, назву й рік беремо з роздачі, щоб вона не лягла в чужу теку; твір тоді без id і постера.
    """
    match = record.match
    released = release_year(row.title)
    if (
        match is not None
        and not row.doubt
        and not (match.kind == "movie" and is_series(row.title))
    ):
        try:
            work = await catalog.details(match)
        except CatalogUnavailable:
            # Мова назви з пошуку: протилежна до мови запиту.
            if other_language(match.title) == "en-US":
                work = WorkDetails(ua=match.title)
            else:
                work = WorkDetails(en=match.title)
        other_film = (
            match.kind == "movie"
            and released is not None
            and work.year is not None
            and abs(released - work.year) > 1
        )
        if not other_film and (work.ua or work.en):
            year = work.year or released
            return ReleaseWork(
                names=WorkNames(work.ua, work.en),
                year=year,
                work=WorkFacts(
                    kind=match.kind,
                    title=work.ua or work.en,
                    other_title=work.en if work.ua else "",
                    year=year,
                    tmdb_id=match.tmdb_id,
                    imdb_id=match.imdb_id,
                    overview=work.overview,
                    poster_url=match.poster,
                ),
            )
    names = WorkNames(en=library_name(WorkNames(), row.title))
    series = (match is not None and match.kind == "tv") or is_series(row.title)
    return ReleaseWork(
        names=names,
        year=released,
        work=WorkFacts(kind="tv" if series else "movie", title=names.en, year=released),
    )


async def release_names(
    catalog: TitleCatalog, record: SearchRecord, row: SearchRow
) -> tuple[WorkNames, int | None]:
    """Назви двома мовами й рік (див. `release_work`)."""
    resolved = await release_work(catalog, record, row)
    return resolved.names, resolved.year


def is_series(release: str) -> bool:
    return SEASON.search(release) is not None or title_episodes(release) is not None


def history_quality(row: SearchRow) -> str:
    named = parse_release(row.title, row.indexer)
    return search_replies.quality(row.res, row.hdr, named.source)


def release_facts(row: SearchRow) -> dict[str, Any]:
    """Дані роздачі для журналу; лінк трекера (з ключем) не входить."""
    return {
        "original_title": row.title,
        "release_size": row.size,
        # Мінус — невідомо (файл `.torrent` без індексатора).
        "seeders": row.seeders if row.seeders >= 0 else None,
        "leechers": row.leechers if row.seeders >= 0 else None,
        "advice": row.advice or None,
        "check_verdict": row.check or None,
        "file": row.file,
    }


async def verify_files(
    catalog: TitleCatalog,
    record: SearchRecord,
    row: SearchRow,
    paths: Sequence[str],
    current_year: int,
) -> FilesVerdict:
    """Звіряє назви файлів із вибраним твором; каталог мовчить — із запитом і роздачею."""
    work = None
    if record.match is not None:
        with suppress(CatalogUnavailable):
            work = await catalog.facts(record.match)
    chosen = Chosen(query=record.query, release=row.title, work=work, doubt=row.doubt)
    return check_files(paths, chosen, current_year=current_year)


def files_refusal(verdict: FilesVerdict) -> str:
    """Чому роздачу не додано; порожньо — файли не суперечать вибору."""
    if verdict.outcome == "other_title":
        what = "у файлах інше, ніж вибрано"
    elif verdict.outcome == "other_season":
        what = "у файлах інший сезон"
    else:
        return ""
    shown = ", ".join(f"«{name[:_NAME]}»" for name in verdict.found[:_SHOWN])
    more = len(verdict.found) - _SHOWN
    return f"{what}: {shown}" + (f" та ще {more}" if more > 0 else "")


def named_by_files(row: SearchRow, verdict: FilesVerdict) -> SearchRow:
    """Файли нічого не кажуть — назву беремо з роздачі, як при сумнівному збігу."""
    return replace(row, doubt=True) if verdict.outcome == "silent" else row
