"""«⏳ Чекати» під результатом пошуку: тайтл із каталогу лягає в лист."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.media import (
    CatalogUnavailable,
    TitleCatalog,
    TitleMatch,
    WorkDetails,
)
from application.ports.messenger import Messenger
from application.ports.searches import SearchRecord
from application.ports.waitlist import WaitEntry, WaitlistUnitOfWork
from application.settings.desk import CurrentSettings
from application.waitlist import replies
from domain.identity.access import Action
from domain.identity.ids import UserId
from domain.search.releases import other_language, split_year
from domain.shared.errors import InvalidValue
from domain.waitlist.conditions import Conditions, initial
from domain.waitlist.confirm_title import sure_match


@dataclass(frozen=True, slots=True)
class Proposal:
    """Що казати перед листом очікування: упевнений твір, варіанти на вибір або чому не додаємо."""

    sure: TitleMatch | None = None
    season: int | None = None  # сезон, якого чекаємо; лише серіал
    options: tuple[TitleMatch, ...] = ()
    problem: str = ""  # `replies.UNKNOWN_WORK` чи `replies.CATALOG_DOWN`
    chosen: bool = False  # твір і сезон вибрала людина: питати нічого, `sure` і `season` — її вибір


@dataclass(frozen=True, kw_only=True)
class AddToWaitlist:
    uow: Callable[[], WaitlistUnitOfWork]
    catalog: TitleCatalog
    messenger: Messenger
    clock: Clock
    ids: IdGenerator
    settings: CurrentSettings  # з них беруться початкові умови нового запису

    async def propose(self, record: SearchRecord) -> Proposal:
        """Нічого не додає: який твір запропонувати людині за запитом пошуку.

        Пошук за вибраним тайтлом уже знає, який твір і сезон: вони й є пропозиція, без запитання.
        """
        if record.chosen and record.match is not None:
            return Proposal(sure=record.match, season=record.season, chosen=True)
        return await self.propose_query(record.query)

    async def propose_query(self, query: str) -> Proposal:
        """Нічого не додає: який твір запропонувати людині за назвою (з роком чи без)."""
        title, year = split_year(query, self.clock.now().year)
        try:
            found = await self.catalog.candidates(title, year, other_language(title))
            sure = sure_match(title, year, found)
            if not found:
                return Proposal(problem=replies.UNKNOWN_WORK)
            if sure is None:
                return Proposal(options=tuple(found[: replies.CHOICES]))
            season = (
                await self.catalog.newest_season(sure.tmdb_id)
                if sure.kind == "tv"
                else None
            )
            return Proposal(sure=sure, season=season)
        except CatalogUnavailable:
            return Proposal(problem=replies.CATALOG_DOWN)

    async def execute(self, record: SearchRecord, user_id: UserId) -> None:
        """Нічого не додає: питає, чи це той твір, або дає вибрати з варіантів."""
        proposal = await self.propose(record)
        if proposal.chosen and proposal.sure is not None:
            await self._add(proposal.sure, user_id, proposal.season)
            return
        if proposal.problem:
            reply = replies.message(proposal.problem)
        elif proposal.sure is None:
            reply = replies.choose(proposal.options, user_id)
        else:
            reply = replies.confirm(proposal.sure, proposal.season, user_id)
        await self.messenger.send(reply)

    async def answer(
        self, action: Action, data: Mapping[str, object], user_id: UserId
    ) -> bool:
        """«Так», вибраний варіант чи «Ні»; чужі натискання ігноруємо. `False` — дані кнопки хибні."""
        if data.get("u") != str(user_id):
            return data.get("u") is not None
        if action is Action.WAIT_NONE:
            await self.messenger.send(replies.message(replies.NOT_ADDED))
            return True
        tmdb_id, kind, name = data.get("t"), data.get("k"), data.get("n")
        if (
            type(tmdb_id) is not int
            or kind not in ("movie", "tv")
            or not isinstance(name, str)
        ):
            return False
        await self._add(TitleMatch(tmdb_id=tmdb_id, kind=kind, title=name), user_id)
        return True

    async def add_work(
        self,
        match: TitleMatch,
        user_id: UserId,
        season: int | None = None,
        conditions: Conditions | None = None,
    ) -> tuple[WaitEntry, bool]:
        """Кладе твір у лист: (запис, чи він новий). `CatalogUnavailable` — каталог мовчить, нічого не додано.

        `season` — вибраний сезон серіалу; не вказано — найновіший. `conditions` — умови запису; не вказано —
        початкові з налаштувань. Така пара вже в листі — повертаємо наявний запис, його умови не міняємо.
        """
        entry = await self._entry(match, user_id, season, conditions)
        async with self.uow() as tx:
            created = await tx.waitlist.add(entry)
            if not created:
                entry = next(
                    other
                    for other in await tx.waitlist.all()
                    if (other.kind, other.tmdb_id, other.season)
                    == (entry.kind, entry.tmdb_id, entry.season)
                )
            await tx.commit()
        return entry, created

    async def check_season(self, match: TitleMatch, season: int) -> None:
        """Сезон, який вибрала людина: число від 1, лише серіалу й лише такий, який знає каталог (також невипущений).

        Каталог сезонів серіалу не знає (`None`) — судити нема з чого, сезон дозволено.
        Raises: InvalidValue: `season` хибний. CatalogUnavailable: TVmaze не відповів.
        """
        if match.kind != "tv":
            raise InvalidValue("season", "Сезон можна вибрати лише для серіалу")
        if season < 1:
            raise InvalidValue("season", "Сезон — число від 1")
        known = await self.catalog.season_list(match.tmdb_id, strict=True)
        if known and season not in {facts.number for facts in known}:
            raise InvalidValue("season", "Такого сезону в каталозі нема")

    async def _add(
        self, match: TitleMatch, user_id: UserId, season: int | None = None
    ) -> None:
        try:
            entry, created = await self.add_work(match, user_id, season)
        except CatalogUnavailable:
            await self.messenger.send(replies.message(replies.CATALOG_DOWN))
            return
        await self.messenger.send(
            replies.added(entry) if created else replies.already(entry)
        )

    async def _entry(
        self,
        match: TitleMatch,
        user_id: UserId,
        chosen_season: int | None,
        chosen: Conditions | None = None,
    ) -> WaitEntry:
        work = await self.catalog.details(match)
        current = await self.settings.current()
        season = chosen_season
        if season is None and match.kind == "tv":
            season = await self.catalog.newest_season(match.tmdb_id)
        return WaitEntry(
            id=self.ids.new(),
            poster=match.poster or await self._poster(match, work),
            kind=match.kind,
            tmdb_id=match.tmdb_id,
            ua=work.ua,
            en=work.en or ("" if work.ua else match.title),
            year=work.year,
            season=season,
            added_at=self.clock.now(),
            user_id=user_id,
            conditions=chosen
            or initial(
                languages=current.languages,
                min_quality=current.min_quality,
                screeners=current.screeners,
            ),
        )

    async def _poster(self, match: TitleMatch, work: WorkDetails) -> str | None:
        """Кнопка Telegram постера не несе: беремо його з каталогу за назвою твору."""
        name = work.en or work.ua or match.title
        found = await self.catalog.candidates(name, work.year, other_language(name))
        same = next(
            (m for m in found if (m.tmdb_id, m.kind) == (match.tmdb_id, match.kind)),
            None,
        )
        return None if same is None else same.poster
