"""Вибір «Стрімити» чи «Скачати» для файлу `.torrent`: рядок пошуку з одного файлу й задача додавання.

Додає ті самі задачі, що й номер із пошуку: звірка файлів, місце, журнал і твір працюють без змін.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Protocol
from uuid import UUID

from application.download.add import DOWNLOAD_JOB
from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import (
    MessageEdit,
    Messenger,
    NoticeKind,
    OutgoingMessage,
    Subject,
    SubjectKind,
)
from application.ports.searches import SearchRecord, SearchRow, SearchUnitOfWork
from application.ports.torrent_files import (
    STORED_LINK,
    TORRENT_FILE_TTL,
    TRACKER,
    Choice,
    Stage,
    TorrentFileRecord,
    TorrentFileUnitOfWork,
)
from application.search import replies as search_replies
from application.settings.profile import CurrentProfile
from application.stream import replies as stream_replies
from application.stream.run import STREAM_JOB
from application.torrent_file.jobs import TORRENT_FILE_CLEAN_JOB
from domain.identity.channel import Channel
from domain.releases.chain_profile import ChainConfig, effective_hdr
from domain.releases.release_parse import parse_release
from domain.shared.errors import Conflict, NotFound

_UKRAINIAN = ("ukr", "uk")


class StartUnitOfWork(TorrentFileUnitOfWork, SearchUnitOfWork, Protocol):
    """Файл і рядок пошуку в одній транзакції."""


_NOT_MEASURED = "Замір не вдався"
_NOTHING_ADDED = "{why} · нічого не додано"


def _advised(advice: str) -> Choice | None:
    """Що радить порада; `None` — не брати чи поради нема."""
    if advice.startswith("🔴") or "мало даних" in advice:
        return None
    if "стрім" in advice:
        return Choice.STREAM
    return Choice.DOWNLOAD if "скачати" in advice else None


@dataclass(frozen=True, kw_only=True)
class StartTorrentFile:
    uow: Callable[[], StartUnitOfWork]
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    ids: IdGenerator
    profile: CurrentProfile

    async def execute(self, record_id: UUID, choice: Choice) -> None:
        """Запис вибору й задача додавання; повтор того самого вибору задачі не дублює."""
        async with self.uow() as tx:
            record = await tx.torrent_files.get(record_id, for_update=True)
            if record is None:
                raise NotFound("Файл .torrent не знайдено")
            if record.choice is None:
                if record.content is None:
                    raise Conflict("Файл .torrent уже прибрано: додай його ще раз")
                chain = (await self.profile.current()).chain
                await tx.searches.save(self._search(record, chain))
                record = replace(record, choice=choice, stage=Stage.CHOSEN)
                await tx.torrent_files.save(record)
                await tx.commit()
            elif record.choice is not choice:
                raise Conflict("Вибір уже зроблено")
        await self._enqueue(record, choice)

    async def decide_if_asked(self, record_id: UUID) -> None:
        """«Виріши за мене»: додає за порадою; поради нема чи вона «не брати» — нічого не додає й каже про це."""
        note = ""
        async with self.uow() as tx:
            record = await tx.torrent_files.get(record_id, for_update=True)
            if record is None or not record.auto or record.choice is not None:
                return
            choice = _advised(record.advice)
            if choice is None:
                why = f"Порада: {record.advice}" if record.advice else _NOT_MEASURED
                note = _NOTHING_ADDED.format(why=why)
                await tx.torrent_files.save(replace(record, auto=False, note=note))
                await tx.commit()
        if choice is not None:
            await self.execute(record_id, choice)
            return
        await self.messenger.send(
            OutgoingMessage(
                title=record.name,
                text=note,
                subject=Subject(SubjectKind.SEARCH, record.id.hex),
                notice=NoticeKind.DECIDED,
            )
        )

    async def _enqueue(self, record: TorrentFileRecord, choice: Choice) -> None:
        stream = choice is Choice.STREAM
        adding = stream_replies.adding(1) if stream else search_replies.downloading(1)
        sent = await self.messenger.send(
            replace(
                adding,
                title=record.name,
                subject=Subject(SubjectKind.SEARCH, record.id.hex),
                # Роздачу обрала «Виріши за мене»: людина дізнається, що саме додано.
                notice=NoticeKind.DECIDED if record.auto else None,
            )
        )
        job = STREAM_JOB if stream else DOWNLOAD_JOB
        payload: dict[str, JsonValue] = {
            "search_id": record.id.hex,
            "number": 1,
            "message_id": sent.id,
            "view_id": self.ids.new().hex,
            "user_id": str(record.user_id),
            "channel": Channel.BOARD.value,
            "torrent_file": record.id.hex,
        }
        queued = await self.queue.enqueue(
            job, payload, unique_key=f"{job}:{record.id.hex}"
        )
        if queued is None:
            await self.messenger.edit(
                sent, MessageEdit(text=search_replies.already_adding(1).text)
            )
            return
        # Додавання не вдалося — файл не лишається назавжди.
        await self.queue.enqueue(
            TORRENT_FILE_CLEAN_JOB,
            {"id": record.id.hex},
            unique_key=f"{TORRENT_FILE_CLEAN_JOB}:{record.id.hex}:chosen",
            run_at=self.clock.now() + TORRENT_FILE_TTL,
        )

    def _search(self, record: TorrentFileRecord, chain: ChainConfig) -> SearchRecord:
        """Пошук з одного рядка: далі шлях такий самий, як після номера з видачі."""
        named = parse_release(record.name)
        facts = record.file
        audio = () if facts is None else facts.audio
        row = SearchRow(
            title=record.name,
            link=f"{STORED_LINK}{record.id.hex}",
            indexer=TRACKER,
            size=record.size,
            seeders=-1,
            res=named.res,
            source=named.source,
            hdr=effective_hdr(named, chain).hdr,
            ua=named.ua_audio or any(a.language in _UKRAINIAN for a in audio),
            advice=record.advice,
            info_hash=record.info_hash,
            check=record.check,
            file=facts,
            on_disk=record.fits,
        )
        match = record.match
        return SearchRecord(
            id=record.id,
            query=record.name,
            created_at=self.clock.now(),
            message_id="",
            rows=(row,),
            rated=True,
            match=match,
            user_id=record.user_id,
            title="" if match is None else match.title,
            year=None if match is None else match.year,
            channel=Channel.BOARD,
        )
