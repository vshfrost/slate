"""Чи запис і нові дані — один твір; адреса малого постера."""

from domain.releases.seasons import SEASON, season_of
from domain.viewing.authorship import plain_name
from domain.works.record_title import read_record_title
from domain.works.work import Work, WorkFacts

_FULL_SIZE = "/w500/"
_SMALL_SIZE = "/w185/"
# Старий агент записував розмір у ГБ з одним знаком після крапки.
_SIZE_SLACK = 1024**3 // 10


def small_poster_url(url: str) -> str:
    """Адреса меншої копії постера (для стіни); адреса без розміру TMDB лишається як є."""
    return url.replace(_FULL_SIZE, _SMALL_SIZE)


def same_release(
    torrent_title: str,
    torrent_size: int,
    record_title: str,
    record_original: str,
    record_size: int | None,
) -> bool:
    """Торент старого TorrServer і запис історії — одна роздача: назва, рік і розмір.

    Роки й сезони порівнюються, лише коли названі з обох боків; запис без розміру не підходить жодному.
    """
    if record_size is None or abs(torrent_size - record_size) > _SIZE_SLACK:
        return False
    torrent = read_record_title(torrent_title)
    record = read_record_title(record_title)
    if torrent.year and record.year and torrent.year != record.year:
        return False
    if (
        SEASON.search(torrent_title)
        and SEASON.search(record_original)
        and season_of(torrent_title) != season_of(record_original)
    ):
        return False
    known = {
        plain_name(name)
        for name in (*record.names, *read_record_title(record_original).names)
    }
    return any(plain_name(name) in known for name in torrent.names if plain_name(name))


def same_work(known: Work, facts: WorkFacts) -> bool:
    """Один твір: однакові id TMDB, а коли в одного id нема — назва, тип і (для фільму) рік.

    Роки сезонів серіалу різні, тож для серіалу рік не зіставляється.
    """
    if known.tmdb_id is not None and facts.tmdb_id is not None:
        return known.tmdb_id == facts.tmdb_id and known.kind == facts.kind
    if known.kind != facts.kind:
        return False
    if (
        known.kind == "movie"
        and known.year is not None
        and facts.year is not None
        and known.year != facts.year
    ):
        return False
    known_names = {plain_name(n) for n in (known.title, known.other_title)} - {""}
    new_names = {plain_name(n) for n in (facts.title, facts.other_title)} - {""}
    return bool(known_names & new_names)
