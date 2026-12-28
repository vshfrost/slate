"""Твір і постер для старих записів: знайти в каталозі за назвою й роком і привʼязати.

Запис лишається без твору, коли назва й рік не дають певного збігу: каталог знайшов інше, рік не збігся чи його нема.
Файл відповідностей задає твір запису напряму, в обхід пошуку.
"""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from application.ports.legacy import LegacyUnitOfWork
from application.ports.media import TitleCatalog, TitleMatch, WorkDetails
from application.ports.played import Played
from application.works.link import LinkWork
from domain.search.releases import other_language
from domain.viewing.authorship import plain_name
from domain.works.record_title import read_record_title
from domain.works.release_head import release_head
from domain.works.work import Work, WorkFacts

type Kind = Literal["movie", "tv"]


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
    """Назва запису журналу: «Дюна / Dune (2021) BDRip 1080p» → «Дюна / Dune», 2021."""
    read = read_record_title(title)
    return Subject(
        " / ".join(read.names),
        read.year,
        "tv" if series or read.series else None,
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

    async def resolve(
        self, titles: Sequence[str], pinned: Collection[UUID] = ()
    ) -> dict[Subject, WorkFacts | None]:
        """Твори записів, що вже в базі без твору, і `titles` (записи, які ще додадуть). Лише читає.

        `pinned` — записи з відповідністю: їх за назвою не шукають.

        Raises: CatalogUnavailable — каталог не відповів.
        """
        async with self.uow() as tx:
            stored = [
                subject_of_title(view.title, series=view.series)
                for view in await tx.viewing.without_work()
                if view.id not in pinned
            ] + [_subject_of_played(p) for p in await tx.played.without_work()]
        found: dict[Subject, WorkFacts | None] = {}
        for subject in [*stored, *(subject_of_title(t) for t in titles)]:
            if subject not in found:
                found[subject] = await self._find(subject)
        return found

    async def find(self, title: str, *, series: bool) -> WorkFacts | None:
        """Твір за назвою запису чи торента; `None` — певного збігу нема.

        Raises: CatalogUnavailable — каталог не відповів.
        """
        return await self._find(subject_of_title(title, series=series))

    async def by_id(self, kind: Kind, tmdb_id: int) -> WorkFacts | None:
        """Твір за id TMDB; `None` — каталог такого не знає."""
        match = await self.catalog.by_id(tmdb_id, kind)
        if match is None:
            return None
        return _facts(match, await self.catalog.details(match))

    async def link(
        self,
        tx: LegacyUnitOfWork,
        found: dict[Subject, WorkFacts | None],
        pinned: Mapping[UUID, WorkFacts],
    ) -> Linked:
        """Дописує твір усім записам без нього: з `pinned` — вказаний, решті — знайдений; інші називає."""
        linked = Linked()
        for view in await tx.viewing.without_work():
            subject = subject_of_title(view.title, series=view.series)
            work = await self._work(tx, pinned.get(view.id) or found.get(subject))
            if work is None:
                linked.unlinked.append(view.title)
                continue
            await tx.viewing.set_work(view.id, work.id)
            await keep_note(tx, release_head(view.title)[0], work)
            linked.records += 1
            linked.works[work.id] = work
        for played in await tx.played.without_work():
            work = await self._work(tx, found.get(_subject_of_played(played)))
            if work is None:
                year = f" ({played.year})" if played.year else ""
                linked.unlinked.append(f"{played.title}{year}")
                continue
            await tx.played.set_work(played.id, work.id)
            await keep_note(tx, played.title, work)
            linked.records += 1
            linked.works[work.id] = work
        linked.unlinked = list(dict.fromkeys(linked.unlinked))
        return linked

    async def _work(self, tx: LegacyUnitOfWork, facts: WorkFacts | None) -> Work | None:
        return None if facts is None else await self.works.link(tx, facts)

    async def _find(self, subject: Subject) -> WorkFacts | None:
        if subject.year is None:
            return None
        found = {}
        for name in subject.names:
            if facts := await self._find_name(subject, name, subject.year):
                found[facts.kind, facts.tmdb_id] = facts
        # Дві назви одного запису ведуть до різних творів — не вгадуємо.
        return next(iter(found.values())) if len(found) == 1 else None

    async def _find_name(
        self, subject: Subject, name: str, year: int
    ) -> WorkFacts | None:
        language = _language(name)
        found = await self._search(subject, name, language, year)
        if subject.kind != "tv" or (found and found.year == year):
            return found
        # Пізній сезон: каталог шукає серіал за роком першого, тож пробуємо й без року.
        found = found or await self._search(subject, name, language, None)
        # Кілька однойменних серіалів могли мати цей сезон — не вгадуємо. Каталог порівнює
        # назви мовою відповіді, тож у знайденого беремо англійську.
        namesakes = await self._series_named(
            (found.other_title or found.title) if found else name, year
        )
        if len(namesakes) > 1:
            return None
        if found or not namesakes:
            return found
        return await self._checked(subject, name, namesakes[0])

    async def _series_named(self, name: str, year: int) -> list[TitleMatch]:
        """Серіали саме з такою назвою, що почалися не пізніше за `year`."""
        matches = await self.catalog.candidates(name, None, _language(name))
        return list(
            {
                match.tmdb_id: match
                for match in matches
                if match.kind == "tv"
                and plain_name(match.title) == plain_name(name)
                and (match.year is None or match.year <= year)
            }.values()
        )

    async def _search(
        self, subject: Subject, name: str, language: str, year: int | None
    ) -> WorkFacts | None:
        match = await self.catalog.find(name, year, language)
        return None if match is None else await self._checked(subject, name, match)

    async def _checked(
        self, subject: Subject, name: str, match: TitleMatch
    ) -> WorkFacts | None:
        """Дані твору, коли збіг певний."""
        if subject.kind and match.kind != subject.kind:
            return None
        details = await self.catalog.details(match)
        if not _certain(subject, name, match, details):
            return None
        return _facts(match, details)


async def keep_note(tx: LegacyUnitOfWork, name: str, work: Work) -> None:
    """Нотатка тайтла, що мав лише назву запису, переходить до твору разом із записом."""
    await tx.notes.fold([f"name:{plain_name(name)}"], f"work:{work.id}")


def _language(name: str) -> str:
    """Мова пошуку в каталозі; назву кирилицею просимо й російською, інакше російська не збіжиться."""
    language = other_language(name)
    return "ru-RU" if language.startswith("en") else language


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
