"""Чи запис і нові дані — один твір; адреса малого постера."""

from domain.works.work import Work, WorkFacts


def small_poster_url(url: str) -> str:
    """Адреса меншої копії постера (для стіни)."""
    raise NotImplementedError


def same_work(known: Work, facts: WorkFacts) -> bool:
    """Один твір: однакові id TMDB, а коли в одного id нема — назва, тип і (для фільму) рік."""
    raise NotImplementedError
