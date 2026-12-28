"""Перенесення даних старого агента в базу однією транзакцією.

Id записів виводяться з їхнього вмісту, тож повторний запуск нічого не дублює.
"""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, tzinfo
from uuid import NAMESPACE_URL, UUID, uuid5

from application.board.wall import Entries
from application.legacy.old_works import OldWorks
from application.ports.legacy import (
    LegacyData,
    LegacyDataError,
    LegacySeries,
    LegacyUnitOfWork,
    LegacyView,
    LegacyWait,
)
from application.ports.media import TitleCatalog
from application.ports.series import SeriesWatch
from application.ports.viewing import View
from application.ports.waitlist import WaitEntry
from domain.identity.ids import UserId
from domain.identity.user import ChatUserId
from domain.releases.library import library_name, release_year
from domain.releases.seasons import season_of
from domain.releases.stream_title import WorkNames
from domain.search.releases import other_language
from domain.series.updates import plain_title
from domain.settings.values import LANGUAGES

# Мови, якими шукав старий агент; стають мовами пошуку, коли власного списку в базі ще нема.
LEGACY_LANGUAGES = ["uk", "ru", "en", "es"]
_NAMESPACE = uuid5(NAMESPACE_URL, "slate:torrserver-agent")


@dataclass(frozen=True, slots=True)
class Tally:
    added: int = 0
    present: int = 0  # уже були в базі


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportReport:
    views: Tally
    series: Tally
    waiting: Tally
    samples: Tally
    skipped: Sequence[str]  # що не вдалося перенести й чому
    linked: int  # записів, яким дописано твір і постер
    unlinked: Sequence[str]  # записи без певного збігу в каталозі


@dataclass(frozen=True, kw_only=True)
class ImportLegacy:
    uow: Callable[[], LegacyUnitOfWork]
    catalog: TitleCatalog
    zone: tzinfo
    old_works: OldWorks

    async def execute(
        self,
        data: LegacyData,
        users: Mapping[str, ChatUserId],
        waitlist_owner: str | None = None,
        author: UserId | None = None,
    ) -> ImportReport:
        """`users` — імʼя старого агента → людина чату; решта шукаються за імʼям у чаті.

        `waitlist_owner` — автор перенесеного листа: старий агент його не зберігав.

        `author` — slate без Telegram (людей чату нема): усі записи, і лист очікування також, належать йому;
        `users` і `waitlist_owner` тоді не потрібні.

        `CatalogUnavailable` і `LegacyDataError` лишають базу без змін.
        """
        if data.waiting and not waitlist_owner and author is None:
            raise LegacyDataError(
                "не знаю, хто додав старий лист очікування: "
                "додай --waitlist-owner <ім'я>"
            )
        skipped: list[str] = []
        # Каталог назв — до транзакції: мережа не тримає її відкритою.
        waiting = await self._waiting(data.waiting, skipped)
        found = await self.old_works.resolve([self._view_title(v) for v in data.views])
        async with self.uow() as tx:
            if waiting and (author is not None or waitlist_owner):
                owner = (
                    author
                    if author is not None
                    else await _owner(tx, str(waitlist_owner), users)
                )
                waiting = [replace(entry, user_id=owner) for entry in waiting]
            views, notes = await self._views(tx, data.views, users, author)
            series = await self._series(tx, data.series, skipped)
            added = _tally([await tx.waitlist.add(e) for e in waiting])
            samples = await self._samples(tx, data)
            await tx.settings.add_missing({LANGUAGES: LEGACY_LANGUAGES})
            # Після записів історії: перенесені й наявні без твору доповнюються разом.
            linked = await self.old_works.link(tx, found)
            # Після твору: від нього залежить, якому тайтлу належить запис.
            await _title_notes(tx, notes)
            await tx.commit()
        report = ImportReport(
            views=views,
            series=series,
            waiting=added,
            samples=samples,
            skipped=skipped,
            linked=linked.records,
            unlinked=linked.unlinked,
        )
        for work in linked.works.values():
            await self.old_works.works.queue_poster(work)
        return report

    @staticmethod
    def _view_title(view: LegacyView) -> str:
        if view.year and view.year not in view.title:
            return f"{view.title} ({view.year})"
        return view.title

    def _midnight(self, day: date) -> datetime:
        return datetime(day.year, day.month, day.day, tzinfo=self.zone)

    async def _views(
        self,
        tx: LegacyUnitOfWork,
        views: Sequence[LegacyView],
        users: Mapping[str, ChatUserId],
        author: UserId | None,
    ) -> tuple[Tally, dict[UUID, str]]:
        """Лічильник і нотатки перенесених записів за їхнім id."""
        people = (
            {view.who: author for view in views}
            if author is not None
            else await _people(tx, views, users)
        )
        seen: Counter[str] = Counter()
        per_day: Counter[date] = Counter()
        added = []
        notes: dict[UUID, str] = {}
        for view in views:
            seen[view.identity] += 1
            record = View(
                id=_id("view", view.identity, seen[view.identity]),
                user_id=people[view.who],
                title=self._view_title(view),
                quality=view.quality,
                tracker=view.tracker,
                info_hash="",
                # У файлі лише дата: секунди зберігають порядок записів дня.
                watched_at=self._midnight(view.day)
                + timedelta(seconds=per_day[view.day]),
                downloaded=view.downloaded,
                note=view.note,
                original_title=view.title,
                release_size=view.size,
                seeders=view.seeders,
                audio_languages=view.languages or None,
            )
            added.append(await tx.viewing.add_view(record))
            if not added[-1]:
                await tx.viewing.complete_view(record)
            notes[record.id] = view.note
            per_day[view.day] += 1
        return _tally(added), notes

    async def _series(
        self,
        tx: LegacyUnitOfWork,
        series: Sequence[LegacySeries],
        skipped: list[str],
    ) -> Tally:
        added = []
        for old in series:
            title = plain_title(old.title)
            if not old.torrent_url:
                skipped.append(f"серіал «{title}»: нема лінку на .torrent топіка")
                continue
            watch = SeriesWatch(
                id=_id("series", old.info_hash),
                info_hash=old.info_hash,
                release_title=title,
                torrent_url=old.torrent_url,
                name=library_name(WorkNames("", ""), title),
                year=release_year(title),
                season=season_of(title),
                have=old.have,
                total=old.total,
                added_at=self._midnight(old.added),
                changed_at=self._midnight(old.changed),
                checked_at=None if old.checked is None else self._midnight(old.checked),
                dead_at=None if old.dead is None else self._midnight(old.dead),
            )
            # slate міг уже замінити роздачу (інший hash) чи сам почати стежити.
            known = any(
                other.id == watch.id
                or other.info_hash == watch.info_hash
                or (other.name, other.year, other.season)
                == (watch.name, watch.year, watch.season)
                for other in await tx.series.everything()
            )
            if not known:
                await tx.series.add(watch)
            added.append(not known)
        return _tally(added)

    async def _waiting(
        self, waiting: Sequence[LegacyWait], skipped: list[str]
    ) -> list[WaitEntry]:
        """Старий агент не зберігав id твору: знаходимо його в каталозі назв за назвою, типом і роком."""
        entries = []
        for old in waiting:
            kind = "tv" if old.series else "movie"
            match = await self.catalog.find(
                old.title, old.year, other_language(old.title)
            )
            work = None
            if match is not None and match.kind == kind:
                work = await self.catalog.details(match)
            if (
                match is None
                or work is None
                or (old.year and work.year and old.year != work.year)
            ):
                year = f" ({old.year})" if old.year else ""
                skipped.append(
                    f"лист очікування: {old.title}{year} — Каталог не знайшов цей твір"
                )
                continue
            entries.append(
                WaitEntry(
                    id=_id("wait", old.id),
                    kind=match.kind,
                    tmdb_id=match.tmdb_id,
                    ua=work.ua,
                    en=work.en or ("" if work.ua else match.title),
                    year=work.year,
                    season=old.season,
                    added_at=self._midnight(old.added),
                    notified=old.notified,
                )
            )
        return entries

    async def _samples(self, tx: LegacyUnitOfWork, data: LegacyData) -> Tally:
        seen: Counter[str] = Counter()
        added = []
        for old in data.samples:
            key = f"{old.measured_at.isoformat()}|{old.sample}"
            seen[key] += 1
            added.append(
                await tx.viewing.add_sample(
                    _id("speed", key, seen[key]), old.sample, old.measured_at
                )
            )
        return _tally(added)


async def _title_notes(tx: LegacyUnitOfWork, notes: Mapping[UUID, str]) -> None:
    """Нотатка тайтла — різні нотатки його перенесених записів від старішої до новішої; наявну не чіпає."""
    entries = Entries(await tx.wall.works())
    texts: dict[str, dict[str, None]] = {}  # ключ тайтла → нотатки без повторів
    for addition in sorted(await tx.wall.additions(), key=lambda a: a.added_at):
        if note := notes.get(addition.view_id):
            key = entries.of(addition.work_id, addition.title, None, release=True).key
            texts.setdefault(key, {})[note] = None
    for key, found in texts.items():
        # Ревізія 0 — лише коли нотатки ще не писали.
        await tx.notes.put(key, "\n\n".join(found), revision=0)


async def _people(
    tx: LegacyUnitOfWork,
    views: Sequence[LegacyView],
    users: Mapping[str, ChatUserId],
) -> dict[str, UserId]:
    people: dict[str, UserId] = {}
    unknown = []
    for who in dict.fromkeys(view.who for view in views):
        if not who:
            people[who] = UserId(_id("nobody"))
            continue
        chat_user_id = users.get(who)
        user = (
            await tx.users.find_by_name(who)
            if chat_user_id is None
            else await tx.users.find_by_chat_user_id(chat_user_id)
        )
        if user is not None:
            people[who] = user.id
        elif chat_user_id is None:
            unknown.append(f"--user {who}=<id в чаті>")
        else:
            unknown.append(f"людини з id {chat_user_id} нема в slate ({who})")
    if unknown:
        raise LegacyDataError(
            "не знаю, чиї записи в історії переглянутого: " + "; ".join(unknown)
        )
    return people


async def _owner(
    tx: LegacyUnitOfWork, who: str, users: Mapping[str, ChatUserId]
) -> UserId:
    chat_user_id = users.get(who)
    user = (
        await tx.users.find_by_name(who)
        if chat_user_id is None
        else await tx.users.find_by_chat_user_id(chat_user_id)
    )
    if user is None:
        raise LegacyDataError(
            f"--waitlist-owner: людину «{who}» не знайдено в slate; "
            f"якщо імʼя в чаті інше, додай --user {who}=<id в чаті>"
        )
    return user.id


def _id(*parts: object) -> UUID:
    return uuid5(_NAMESPACE, "\n".join(str(part) for part in parts))


def _tally(added: Sequence[bool]) -> Tally:
    return Tally(added=sum(added), present=len(added) - sum(added))
