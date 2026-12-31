"""Задача пошуку: Prowlarr двома мовами → порада → по задачі перевірки на роздачу.

`DeliverSearch` надсилає результат, щойно є що радити, і доповнює те саме повідомлення, поки йдуть перевірки.
"""

import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import timedelta
from uuid import UUID

from application.download.space import SpaceLeft
from application.ports.clock import Clock
from application.ports.concurrency import Concurrently
from application.ports.job_queue import JobAbandoned, JobQueue, JsonValue
from application.ports.media import (
    CatalogUnavailable,
    IndexUnavailable,
    ReleaseIndex,
    TitleCatalog,
    TitleMatch,
    TrackerStatus,
    WorkDetails,
)
from application.ports.messenger import (
    CardBlock,
    MessageEdit,
    Messenger,
    NoticeKind,
    OutgoingMessage,
    SentMessage,
    Subject,
    SubjectKind,
)
from application.ports.searches import SearchRecord, SearchRow, SearchUnitOfWork
from application.search import replies
from application.search.check import (
    SEARCH_CHECK_JOB,
    check_order_of,
    deliver_job_of,
)
from application.search.owned import Owned, OwnedLookup
from application.search.reuse import Asker, copy_of, pick, waiting
from application.search.selection import Selection
from application.search.start import SEARCH_JOB
from application.search.trackers import is_disabled
from application.settings.profile import CurrentProfile, ViewProfile
from application.waitlist.choice import release_of
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.releases.chain_profile import effective_hdr
from domain.releases.file_check import Verdict
from domain.releases.ownership import magnet_hash
from domain.releases.quality_sort import RankedRow, is_wanted, sort_by_quality
from domain.releases.release_parse import parse_release
from domain.releases.seasons import season_of, title_episodes
from domain.search.check_order import check_order
from domain.search.releases import (
    FoundRelease,
    merge_releases,
    other_language,
    split_year,
)
from domain.search.relevance import Fit, judge
from domain.search.reuse import reuse_key
from domain.search.title_languages import worth_checking
from domain.series.series_check import analyze_series
from domain.settings.values import DEFAULT_LANGUAGES, DEFAULT_MIN_QUALITY
from domain.viewing.advisor import AdviceRequest, advise
from domain.waitlist.choice import fits_screen
from domain.waitlist.conditions import Conditions, searchable

MAX_ROWS = 200  # стільки найкращих роздач зберігаємо (25 сторінок)
MAX_SEASONS = 5  # скільки різних сезонів питаємо в каталозі за один пошук
FOLLOW_EVERY = timedelta(
    seconds=5
)  # як часто той, хто чекає на пошук, що йде, дивиться, чи він завершений

SEARCH_FAILED = "Пошук не вдався. Спробуй пізніше."
INDEX_DOWN = "Пошук не вдався: Prowlarr не відповідає. Спробуй пізніше."
NO_SECOND_LANGUAGE = "другою мовою не перевірено"
CATALOG_DOWN = "Каталог не відповідає: шукав лише твоєю назвою, поради неточні"


@dataclass(frozen=True, slots=True)
class _Ranked(RankedRow):
    found: FoundRelease
    doubt: bool


@dataclass(frozen=True, slots=True)
class _Basis:
    """Що відомо на мить пошуку й однаково для всіх рядків: чим володіємо і чинний ліміт з профілем ТВ."""

    owned: Owned
    profile: ViewProfile


@dataclass(frozen=True, slots=True, kw_only=True)
class Found:
    """Що дав пошук: рядки видачі з порадою й те, чого не вдалося дізнатись."""

    rows: tuple[SearchRow, ...]
    rated: bool
    trailers: int
    notes: tuple[str, ...]
    dropped: int = 0  # роздачі інших творів і сезонів
    original: str = ""  # мова оригіналу; порожньо — невідома
    languages: tuple[str, ...] = DEFAULT_LANGUAGES
    foreign: int = 0  # роздачі, назва яких називає лише мови не зі списку
    below: int = (
        0  # роздачі нижчі за найнижчу якість, а також екранки, коли їх не дозволено
    )
    min_quality: str = DEFAULT_MIN_QUALITY
    screeners: bool = False


def _fingerprint(
    title: str,
    text: str,
    buttons: replies.Keyboard,
    card: tuple[CardBlock, ...],
) -> str:
    return hashlib.sha256(repr((title, text, buttons, card)).encode()).hexdigest()


@dataclass(frozen=True, kw_only=True)
class DeliverSearch:
    """Задача після останньої перевірки: надсилає результат пошуку."""

    uow: Callable[[], SearchUnitOfWork]
    messenger: Messenger
    space: SpaceLeft | None = None

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Перше надсилання — щойно є що радити; далі правиться те саме повідомлення.

        Повтор задачі не надсилає результат удруге: запис під замком, `message_id` у ньому.
        """
        search_id = UUID(str(payload["search_id"]))
        # Залишок — до замка запису: qBittorrent відповідає не миттєво.
        left, counted = (
            (None, False) if self.space is None else await self.space.for_search()
        )
        async with self.uow() as tx:
            record = await tx.searches.get(search_id, for_update=True)
            if record is None:
                return
            record = replace(record, space_left=left, space_counted=counted)
            title = replies.results_title(record)
            text, buttons = replies.results(record)
            card = replies.results_card(record)
            shown = _fingerprint(title, text, buttons, card)
            # Звертання лише до автора з чату, і лише коли пошук завершено: правки Telegram не сповіщає.
            author = None if record.channel is Channel.BOARD else record.user_id
            done = not replies.is_checking(record)
            if record.message_id:
                # Один `commit` наприкінці: проміжний зняв би замок, і друга задача надіслала б «завершено» вдруге.
                if record.shown != shown:
                    await self.messenger.edit(
                        SentMessage(record.message_id),
                        MessageEdit(title=title, text=text, buttons=buttons, card=card),
                    )
                    record = replace(record, shown=shown)
                    await tx.searches.save(record)
                if done and author is not None and not record.addressed:
                    await self.messenger.send(
                        replies.search_done(record, record.message_id)
                    )
                    record = replace(record, addressed=True)
                    await tx.searches.save(record)
                await tx.commit()
                return
            if not done and not replies.build_layout(record).buttons:
                return
            sent = await self.messenger.send(
                OutgoingMessage(
                    title=title,
                    text=text,
                    buttons=buttons,
                    card=card,
                    image=None if record.match is None else record.match.poster,
                    mention=author if done else None,
                    subject=Subject(SubjectKind.SEARCH, record.id.hex),
                    notice=NoticeKind.SEARCH_READY,
                )
            )
            await tx.searches.save(
                replace(
                    record,
                    message_id=sent.id,
                    shown=shown,
                    addressed=done and author is not None,
                )
            )
            await tx.commit()


@dataclass(frozen=True, kw_only=True)
class RunSearch:
    uow: Callable[[], SearchUnitOfWork]
    index: ReleaseIndex
    catalog: TitleCatalog
    messenger: Messenger
    clock: Clock
    profile: CurrentProfile
    queue: JobQueue
    owned: OwnedLookup
    concurrently: Concurrently
    trackers: TrackerStatus | None = (
        None  # стан трекерів Prowlarr; нема — без примітки про блокування
    )

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Повторне виконання (після збою) не шукає вдруге: готові висновки лишаються."""
        query = str(payload["query"])
        search_id = UUID(str(payload["search_id"]))
        # Задача, поставлена до появи авторів, його не має.
        author = payload.get("user_id")
        channel = Channel.parse(payload.get("channel"))
        selection = Selection.of_payload(payload)
        async with self.uow() as tx:
            record = await tx.searches.get(search_id)
        # Запис борди без рядків (`pending`) лише чекає воркера; готові висновки не шукаються вдруге.
        if record is not None and record.failure:
            return  # пошук уже впав і про це сказано
        key = ""
        if record is None or record.pending:
            key = await self._reuse_key(query, selection)
            if await self._reuse(key, payload):
                return
            try:
                record = await self._prepare(
                    search_id,
                    query,
                    None if author is None else UserId.parse(str(author)),
                    channel,
                    key,
                    selection,
                )
            except IndexUnavailable:
                await self._fail(query, INDEX_DOWN, search_id, channel, author)
                return
            except Exception as error:
                await self._fail(query, SEARCH_FAILED, search_id, channel, author)
                # Людині вже відповіли: повтор надіслав би помилку ще раз.
                raise JobAbandoned(f"{type(error).__name__}: {error}") from error
        # Перевірки, що вже стоять у черзі, ключ не задвоїть: і після першого результату пошук іде далі.
        await self.enqueue_checks(record, author)

    async def _reuse_key(self, query: str, selection: Selection | None) -> str:
        profile = await self.profile.current()
        return reuse_key(
            query,
            languages=profile.languages,
            min_quality=profile.min_quality,
            screeners=profile.screeners,
            disabled_trackers=profile.disabled_trackers,
            advice=(profile.limit_bytes, profile.chain.dv, profile.chain.link_mbps),
            title=None if selection is None else selection.reuse,
        )

    async def _reuse(self, key: str, payload: Mapping[str, JsonValue]) -> bool:
        """Такий самий пошук уже є: завершений віддає видачу, той, що йде, — її чекають. `False` — шукати самим.

        Перший із однакових запитів лишає запис із ключем, тож усі наступні бачать, що пошук іде.
        """
        author = payload.get("user_id")
        asker = Asker(
            search_id=UUID(str(payload["search_id"])),
            query=str(payload["query"]),
            user_id=None if author is None else UserId.parse(str(author)),
            channel=Channel.parse(payload.get("channel")),
        )
        async with self.uow() as tx:
            await tx.searches.lock_reuse(key)
            mine = await tx.searches.get(asker.search_id, for_update=True)
            found = pick(
                await tx.searches.reusable(key, exclude=asker.search_id),
                self.clock.now(),
            )
            if found is None or not found.done:
                follows = None if found is None else found.record.id
                await tx.searches.save(
                    waiting(mine, asker, now=self.clock.now(), key=key, follows=follows)
                )
                await tx.commit()
        if found is None:
            return False
        if found.done:
            await self._copy(found.record, asker)
        else:
            await self._wait(asker.search_id, payload)
        return True

    async def _copy(self, leader: SearchRecord, asker: Asker) -> None:
        """Видача завершеного пошуку для цієї людини; позначки «вже є» свіжі."""
        owned = await self.owned.snapshot()
        record = copy_of(leader, asker, now=self.clock.now())
        record = replace(
            record,
            rows=tuple(
                replace(row, owned=owned.label(row.info_hash)) if row.info_hash else row
                for row in record.rows
            ),
        )
        await self._save(record)
        user = None if asker.user_id is None else str(asker.user_id)
        await self.enqueue_checks(record, user)

    async def _wait(self, search_id: UUID, payload: Mapping[str, JsonValue]) -> None:
        """Та сама задача пошуку ще раз за мить: дивиться, чи пошук, якого чекаємо, завершено."""
        number = int(str(payload.get("follow", 0))) + 1
        await self.queue.enqueue(
            SEARCH_JOB,
            {**payload, "follow": number},
            unique_key=f"{SEARCH_JOB}:{search_id.hex}:follow:{number}",
            run_at=self.clock.now() + FOLLOW_EVERY,
        )

    async def enqueue_checks(self, record: SearchRecord, author: JsonValue) -> None:
        """Задача на кожну обрану неперевірену роздачу; нема таких — одразу надсилання.

        Майже мертві роздачі не перевіряються: вони позначені як неперевірені, у видачі їх нема.
        Повторний виклик нічого не задвоює: ключі задач ті самі.
        """
        order = check_order(record.rows, record.languages)
        pending = [index for index in order if not record.rows[index].check]
        skipped = {
            index
            for index, row in enumerate(record.rows)
            if not row.check and index not in order
        }
        if skipped:
            await self._skip(record.id, skipped)
        for place, index in enumerate(pending):
            await self.queue.enqueue(
                SEARCH_CHECK_JOB,
                {"search_id": record.id.hex, "index": index, "user_id": author},
                unique_key=f"{SEARCH_CHECK_JOB}:{record.id.hex}:{index}",
                run_at=check_order_of(record) + timedelta(microseconds=place),
            )
        if not pending:
            await self._finished(record.id)
            deliver = deliver_job_of(record)
            await self.queue.enqueue(
                deliver,
                {"search_id": record.id.hex},
                unique_key=f"{deliver}:{record.id.hex}",
            )

    async def _finished(self, search_id: UUID) -> None:
        """Час завершення пошуку, від якого рахується свіжість: ставиться раз."""
        async with self.uow() as tx:
            record = await tx.searches.get(search_id, for_update=True)
            if record is None or record.finished_at is not None:
                return
            await tx.searches.save(replace(record, finished_at=self.clock.now()))
            await tx.commit()

    async def _skip(self, search_id: UUID, skipped: set[int]) -> None:
        """Пропущені роздачі — як ті, що не вдалося перевірити: без висновку вони тримали б пошук."""
        async with self.uow() as tx:
            record = await tx.searches.get(search_id, for_update=True)
            if record is None:
                return
            rows = tuple(
                replace(
                    row, check=replies.short_verdict(Verdict.UNKNOWN), unwanted=True
                )
                if index in skipped and not row.check
                else row
                for index, row in enumerate(record.rows)
            )
            await tx.searches.save(replace(record, rows=rows))
            await tx.commit()

    async def _prepare(  # noqa: PLR0913, PLR0917 — що шукаємо, для кого, за яким ключем і за яким вибором
        self,
        search_id: UUID,
        query: str,
        user_id: UserId | None,
        channel: Channel | None,
        key: str = "",
        selection: Selection | None = None,
    ) -> SearchRecord:
        """Шукає й зберігає результат ще без повідомлення; `key` — за ним цей пошук можуть узяти.

        Вибраний тайтл береться з каталогу за id, а не вгадується з тексту; для серіалу сезон — вибраний чи найновіший.
        """
        match: TitleMatch | None = None
        season: int | None = None
        catalog_down = False
        title, year = split_year(query, self.clock.now().year)
        try:
            if selection is None:
                match = await self.catalog.find(title, year, other_language(title))
            else:
                match = await self._chosen(selection)
                season = await self._season(selection)
        except CatalogUnavailable:
            catalog_down = True
        chosen = selection is not None and match is not None
        found = await self.collect(
            query,
            match,
            title=title,
            year=year,
            catalog_down=catalog_down,
            chosen=chosen,
            season=season,
        )
        return await self.store(
            found,
            search_id=search_id,
            query=query,
            match=match,
            user_id=user_id,
            channel=channel,
            key=key,
            chosen=chosen,
            season=season,
        )

    async def _chosen(self, selection: Selection) -> TitleMatch:
        match = await self.catalog.by_id(selection.tmdb_id, selection.kind)
        if match is None:
            raise LookupError(f"Тайтла {selection.tmdb_id} нема в каталозі")
        return match

    async def _season(self, selection: Selection) -> int | None:
        if selection.kind != "tv":
            return None
        if selection.season is not None:
            return selection.season
        return await self.catalog.newest_season(selection.tmdb_id)

    async def store(  # noqa: PLR0913 — що пошук знає про себе, окремо від знайденого
        self,
        found: Found,
        *,
        search_id: UUID,
        query: str,
        match: TitleMatch | None,
        user_id: UserId | None,
        channel: Channel | None,
        wait_id: UUID | None = None,
        key: str = "",
        chosen: bool = False,
        season: int | None = None,
    ) -> SearchRecord:
        """Зберігає знайдене як пошук ще без повідомлення; `wait_id` — це пошук листа очікування."""
        work = await self._work(match)
        record = SearchRecord(
            id=search_id,
            query=query,
            created_at=self.clock.now(),
            message_id="",
            rows=found.rows,
            rated=found.rated,
            trailers=found.trailers,
            notes=found.notes,
            dropped=found.dropped,
            original=found.original,
            languages=found.languages,
            foreign=found.foreign,
            below=found.below,
            min_quality=found.min_quality,
            screeners=found.screeners,
            match=match,
            user_id=user_id,
            title=work.ua or work.en,
            year=work.year,
            channel=channel,
            wait_id=wait_id,
            reuse_key=key,
            chosen=chosen,
            season=season,
        )
        # Запис є до перевірок: вони пишуть у нього висновки.
        await self._save(record)
        return record

    async def _work(self, match: TitleMatch | None) -> WorkDetails:
        """Назва й рік для заголовка; каталог мовчить — порожньо, заголовок візьме запит."""
        if match is None:
            return WorkDetails()
        try:
            return await self.catalog.details(match)
        except CatalogUnavailable:
            return WorkDetails()

    async def _fail(
        self,
        query: str,
        reason: str,
        search_id: UUID,
        channel: Channel | None,
        author: JsonValue,
    ) -> None:
        """Людині відповідь: у чат — повідомлення зі зверненням до автора, на борді — текст у самому пошуку."""
        if channel is not Channel.BOARD:
            mention = None if author is None else UserId.parse(str(author))
            await self.messenger.send(
                replies.search_failed(query, reason, search_id.hex, mention)
            )
        async with self.uow() as tx:
            record = await tx.searches.get(search_id, for_update=True)
            if record is None and channel is not Channel.BOARD:
                # Запису ще нема: за ним хід пошуку в чаті бачить, що пошук упав.
                record = SearchRecord(
                    id=search_id,
                    query=query,
                    created_at=self.clock.now(),
                    message_id="",
                    rows=(),
                    user_id=None if author is None else UserId.parse(str(author)),
                    channel=channel,
                )
            if record is not None:
                await tx.searches.save(replace(record, pending=False, failure=reason))
                await tx.commit()

    async def _save(self, record: SearchRecord) -> None:
        async with self.uow() as tx:
            await tx.searches.save(record)
            await tx.commit()

    async def collect(  # noqa: PLR0913 — запит, твір і вибір людини окремими аргументами
        self,
        query: str,
        match: TitleMatch | None,
        *,
        title: str,
        year: int | None,
        catalog_down: bool = False,
        chosen: bool = False,
        season: int | None = None,
        wanted: Conditions | None = None,
    ) -> Found:
        """Prowlarr двома мовами → порада; `IndexUnavailable` — головний запит не вдався.

        `chosen` — `match` вибрала людина: роздачі інших років і сезонів відсіюються за ним, а не за текстом запиту.
        `wanted` — умови запису листа: вони, а не налаштування пошуку, вирішують мови, найнижчу якість, екранки,
        роздільність, діапазон і джерело (мови доріжок відомі лише після читання файлу).
        """
        notes: list[str] = []
        if chosen and match is not None and match.kind == "tv":
            # Рік початку серіалу не годиться: роздачі нових сезонів мають власний рік.
            query, year = title, None
        else:
            year = match.year if chosen and match else year
        extra = await self._other_names(match, title, year, chosen=chosen)
        releases, no_second = await self._releases(query, extra)
        if no_second:
            notes.append(NO_SECOND_LANGUAGE)

        profile = await self.profile.current()
        languages = profile.languages
        min_quality = profile.min_quality
        screeners = profile.screeners
        if wanted is None:
            notes += await self._blocked_note(profile.disabled_trackers)
        if wanted is not None:
            languages = searchable(wanted, languages)
            min_quality = wanted.resolutions[0]
            screeners = "cam" in wanted.sources
        releases, trailers = merge_releases(releases)
        fits, catalog_down = await self._judge(
            releases, query, match, catalog_down, chosen=chosen, season=season
        )
        named = [
            (r, fit) for r, fit in zip(releases, fits, strict=True) if fit != "other"
        ]
        # Назва, що прямо називає лише чужі мови, файл не вартує перевірки.
        listed = [(r, fit) for r, fit in named if worth_checking(r.title, languages)]
        foreign = len(named) - len(listed)
        parsed = [
            _Ranked(
                parse_release(r.title, r.indexer),
                r.seeders,
                r.size,
                r,
                fit == "doubt",
            )
            for r, fit in listed
        ]
        # Нижчу за найнижчу якість роздачу, невідому роздільність і зайву екранку не перевіряємо.
        suited = [
            row for row in parsed if is_wanted(row.release, min_quality, screeners)
        ]
        ranked = sort_by_quality(suited, profile.chain)[:MAX_ROWS]

        runtime: int | None = None
        original: str | None = None
        episodes: dict[int, int | None] = {}
        if match is not None and ranked:
            try:
                runtime = await self.catalog.runtime_min(match)
                original = await self.catalog.original_language(match)
                episodes = await self._season_episodes(match, ranked)
            except CatalogUnavailable:
                catalog_down = True
        if catalog_down:
            notes.append(CATALOG_DOWN)

        owned = await self.owned.snapshot()
        rows = tuple(
            self._row(r, match, runtime, episodes, _Basis(owned, profile))
            for r in ranked
        )
        if wanted is not None:
            rows = tuple(r for r in rows if fits_screen(wanted, release_of(r)))
        return Found(
            rows=rows,
            rated=runtime is not None,
            trailers=trailers,
            notes=tuple(notes),
            dropped=len(releases) - len(named),
            original=original or "",
            languages=languages,
            foreign=foreign,
            below=len(parsed) - len(suited),
            min_quality=min_quality,
            screeners=screeners,
        )

    async def _releases(
        self, query: str, extra: list[str]
    ) -> tuple[list[FoundRelease], bool]:
        """Роздачі за запитом і додатковими назвами; `True` — якийсь додатковий запит не вдався.

        Головний запит не вдався — `IndexUnavailable`.
        """
        if not extra:
            return await self.index.search(query), False
        # Усі назви одразу: додаткові запити не чекають відповіді першого (до 120 с).
        first, second = await self.concurrently.settle(
            self.index.search(query), self._extra_releases(extra)
        )
        if isinstance(first, Exception):
            raise first
        if isinstance(second, Exception):
            raise second
        more, failed = second
        return first + more, failed

    async def _other_names(
        self, match: TitleMatch | None, title: str, year: int | None, *, chosen: bool
    ) -> list[str]:
        """Запити, крім головного: з назвою тайтла, якої в запиті ще нема, з роком (серіал — без нього: `year=None`).

        Вибраний тайтл дає обидві назви каталогу (українську й англійську), пошук за текстом — лише назву твору, що вгадав каталог.
        """
        if match is None:
            return []
        if not chosen:
            other = _other_query(match, title, year)
            return [] if other is None else [other]
        names = [match.title]
        try:
            details = await self.catalog.details(match)
        except CatalogUnavailable:
            details = WorkDetails()
        names += [details.ua, details.en]
        seen = {title.casefold()}
        queries: list[str] = []
        for name in names:
            if not name or name.casefold() in seen:
                continue
            seen.add(name.casefold())
            queries.append(name if year is None else f"{name} {year}")
        return queries

    async def _extra_releases(
        self, queries: list[str]
    ) -> tuple[list[FoundRelease], bool]:
        """Роздачі за додатковими запитами й чи якийсь із них не вдався (`IndexUnavailable`)."""
        if len(queries) == 1:
            try:
                return await self.index.search(queries[0]), False
            except IndexUnavailable:
                return [], True
        first, second = await self.concurrently.settle(
            self.index.search(queries[0]), self.index.search(queries[1])
        )
        found: list[FoundRelease] = []
        failed = False
        for answer in (first, second):
            if isinstance(answer, IndexUnavailable):
                failed = True
            elif isinstance(answer, Exception):
                raise answer
            else:
                found += answer
        return found, failed

    async def _blocked_note(self, disabled: frozenset[str]) -> list[str]:
        """Примітка про увімкнені трекери, яких Prowlarr тимчасово не питає; стан не віддано — без примітки."""
        if self.trackers is None:
            return []
        try:
            states = await self.trackers.states()
        except IndexUnavailable:
            return []
        now = self.clock.now()
        names = [
            state.name
            for state in states
            if state.enabled
            and state.blocked_till is not None
            and state.blocked_till > now
            and not is_disabled(state.name, disabled)
        ]
        if not names:
            return []
        if len(names) == 1:
            return [f"{names[0]} тимчасово не відповідає, його роздач тут нема"]
        return [f"{', '.join(names)} тимчасово не відповідають, їхніх роздач тут нема"]

    async def _judge(  # noqa: PLR0913 — вибір людини окремими іменованими аргументами
        self,
        releases: Sequence[FoundRelease],
        query: str,
        match: TitleMatch | None,
        catalog_down: bool,
        *,
        chosen: bool = False,
        season: int | None = None,
    ) -> tuple[list[Fit], bool]:
        """Який із роздач той твір; (вердикти, чи каталог мовчить).

        Каталог мовчить — нічого не відсіюємо, але жоден збіг не певний.
        """
        work = None
        if match is not None and releases and not catalog_down:
            try:
                work = await self.catalog.facts(match)
            except CatalogUnavailable:
                catalog_down = True
        if catalog_down:
            return ["doubt"] * len(releases), True
        year = self.clock.now().year
        return [
            judge(
                r.title,
                query=query,
                work=work,
                current_year=year,
                chosen=chosen,
                season=season,
            )
            for r in releases
        ], False

    async def _season_episodes(
        self, match: TitleMatch, ranked: Sequence[_Ranked]
    ) -> dict[int, int | None]:
        """Кількість серій сезонів, яких не названо в самих роздачах."""
        if match.kind != "tv":
            return {}
        seasons = dict.fromkeys(
            season_of(r.found.title)
            for r in ranked
            if title_episodes(r.found.title) is None
        )
        return {
            season: await self.catalog.season_episodes(match.tmdb_id, season)
            for season in list(seasons)[:MAX_SEASONS]
        }

    def _row(
        self,
        ranked: _Ranked,
        match: TitleMatch | None,
        runtime: int | None,
        episodes: Mapping[int, int | None],
        basis: _Basis,
    ) -> SearchRow:
        found, release = ranked.found, ranked.release
        owned, profile = basis.owned, basis.profile
        series = analyze_series(
            found.title,
            found.category,
            [],
            lambda _, season: episodes.get(season),
        )
        count = (series.have or series.total) if series.is_series else 1
        # Тривалість фільму не годиться для серіалу й навпаки.
        fits = match is not None and (match.kind == "tv") == series.is_series
        advice = advise(
            AdviceRequest(
                title=found.title,
                size_bytes=found.size,
                seeders=found.seeders,
                leechers=found.leechers,
                runtime_min=runtime if fits and count else None,
                episodes=count or 1,
                space_bytes=profile.limit_bytes,
                release=release,
            ),
            profile.advisor,
        )
        info_hash = found.info_hash or magnet_hash(found.link)
        return SearchRow(
            title=found.title,
            link=found.link,
            indexer=found.indexer,
            size=found.size,
            seeders=found.seeders,
            res=release.res,
            source=release.source,
            hdr=effective_hdr(release, profile.chain).hdr,
            ua=release.ua_audio,
            advice=advice.advice,
            info_hash=info_hash,
            torrent_url=found.torrent_url,
            owned=owned.label(info_hash),
            leechers=found.leechers,
            doubt=ranked.doubt,
            on_disk=not found.size or found.size <= profile.limit_bytes,
            speed_mbps=advice.speed_mbps,
            bitrate_mbps=advice.bitrate_mbps,
        )


def _other_query(match: TitleMatch | None, title: str, year: int | None) -> str | None:
    """Запит другою назвою (з тим самим роком); `None` — другої назви нема."""
    if match is None or match.title.casefold() == title.casefold():
        return None
    return match.title if year is None else f"{match.title} {year}"
