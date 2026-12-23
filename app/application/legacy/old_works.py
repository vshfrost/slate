"""Твір і постер для старих записів: знайти в каталозі за назвою й роком і привʼязати.

Запис лишається без твору, коли назва й рік не дають певного збігу: каталог знайшов інше, рік не збігся чи його нема.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from application.ports.legacy import LegacyUnitOfWork
from application.ports.media import TitleCatalog, TitleMatch, WorkDetails
from application.ports.played import Played
from application.works.link import LinkWork
from domain.releases.library import release_year
from domain.search.releases import other_language
from domain.viewing.authorship import plain_name
from domain.works.work import Work, WorkFacts

type Kind = Literal["movie", "tv"]

_TRAILING_YEAR = re.compile(r"\s*\((?:19|20)\d\d\)\s*$")


@dataclass(frozen=True, slots=True)
class Subject:
    """Що шукаємо в каталозі: назва (можливо «UA / EN»), рік і тип, коли він відомий."""

    name: str
    year: int | None
    kind: Kind | None = None

    @property
    def names(self) -> list[str]:
        return [part.strip() for part in self.name.split(" / ") if part.strip()]


def subject_of_title(title: str, *, series: bool = False) -> Subject:
    """Назва запису журналу: «Dune (2021)» → «Dune», 2021."""
    return Subject(
        _TRAILING_YEAR.sub("", title).strip(),
        release_year(title),
        "tv" if series else None,
    )


@dataclass(slots=True)
class Linked:
    records: int = 0  # записів, яким дописано твір
    works: dict[UUID, Work] = field(default_factory=dict)  # твори, яких торкнулося
    unlinked: list[str] = field(default_factory=list)  # записи без певного збігу


@dataclass(frozen=True, kw_only=True)
class OldWorks:
    uow: Callable[[], LegacyUnitOfWork]
    catalog: TitleCatalog
    works: LinkWork

    async def resolve(self, titles: Sequence[str]) -> dict[Subject, WorkFacts | None]:
        """Твори записів, що вже в базі без твору, і `titles` (записи, які ще додадуть). Лише читає.

        Raises: CatalogUnavailable — каталог не відповів.
        """
        async with self.uow() as tx:
            stored = [
                subject_of_title(view.title, series=view.series)
                for view in await tx.viewing.without_work()
            ] + [_subject_of_played(p) for p in await tx.played.without_work()]
        found: dict[Subject, WorkFacts | None] = {}
        for subject in [*stored, *(subject_of_title(t) for t in titles)]:
            if subject not in found:
                found[subject] = await self._find(subject)
        return found

    async def link(
        self, tx: LegacyUnitOfWork, found: dict[Subject, WorkFacts | None]
    ) -> Linked:
        """Дописує твір усім записам без нього, чий збіг знайдено; решту називає."""
        linked = Linked()
        for view in await tx.viewing.without_work():
            subject = subject_of_title(view.title, series=view.series)
            work = await self._work(tx, found.get(subject))
            if work is None:
                linked.unlinked.append(view.title)
                continue
            await tx.viewing.set_work(view.id, work.id)
            linked.records += 1
            linked.works[work.id] = work
        for played in await tx.played.without_work():
            work = await self._work(tx, found.get(_subject_of_played(played)))
            if work is None:
                year = f" ({played.year})" if played.year else ""
                linked.unlinked.append(f"{played.title}{year}")
                continue
            await tx.played.set_work(played.id, work.id)
            linked.records += 1
            linked.works[work.id] = work
        linked.unlinked = list(dict.fromkeys(linked.unlinked))
        return linked

    async def _work(self, tx: LegacyUnitOfWork, facts: WorkFacts | None) -> Work | None:
        return None if facts is None else await self.works.link(tx, facts)

    async def _find(self, subject: Subject) -> WorkFacts | None:
        if subject.year is None:
            return None
        for name in subject.names:
            match = await self.catalog.find(name, subject.year, other_language(name))
            if match is None or (subject.kind and match.kind != subject.kind):
                continue
            details = await self.catalog.details(match)
            if _certain(subject, name, match, details):
                return _facts(match, details)
        return None


def _subject_of_played(played: Played) -> Subject:
    return Subject(
        played.title, played.year, "movie" if played.kind == "movie" else "tv"
    )


def _certain(subject: Subject, name: str, match: TitleMatch, work: WorkDetails) -> bool:
    """Назва збігається з однією з назв твору, а рік — з роком виходу (серіал — не раніше першого сезону)."""
    year = work.year or match.year
    if subject.year is None or year is None:
        return False
    names = {plain_name(n) for n in (work.ua, work.en, match.title)} - {""}
    if plain_name(name) not in names:
        return False
    if match.kind == "movie":
        return subject.year == year
    return subject.year >= year


def _facts(match: TitleMatch, work: WorkDetails) -> WorkFacts:
    return WorkFacts(
        kind=match.kind,
        title=work.ua or work.en or match.title,
        other_title=work.en if work.ua else "",
        year=work.year or match.year,
        tmdb_id=match.tmdb_id,
        imdb_id=match.imdb_id,
        overview=work.overview,
        poster_url=match.poster,
    )
