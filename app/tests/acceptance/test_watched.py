"""Кроки для features/watched_list.feature, watched_notes.feature і watched_authors*.feature."""

import json
import re
from datetime import UTC, datetime, timedelta
from functools import partial
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.find_question import FindQuestion
from application.chat.use_cases import ChatPerson, HandleChatClick, HandleChatMessage
from application.download.remove import DownloadClicks
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.now.remove import NowClicks
from application.now.show import NowList
from application.played.record import PlaybackEvent, RecordPlayback
from application.ports.messenger import Button
from application.ports.played import Played
from application.ports.viewing import View
from application.search.clicks import SearchClicks
from application.search.owned import OwnedLookup
from application.search.start import StartSearch
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from domain.releases.file_facts import AudioFacts, FileFacts, SubtitleFacts, VideoFacts
from domain.viewing.download_result import DownloadResult
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.messenger import FakeMessenger
from tests.support.series import series_list
from tests.support.title_notes import id_of, notes_of, played_notes, read_text
from tests.support.torrents import FakeDownloads, FakeStreamer
from tests.support.waitlist import add_to_waitlist, wait_clicks, wait_list
from tests.support.watched import Watched, watched

scenarios(
    "features/watched_list.feature",
    "features/watched_notes.feature",
    "features/watched_authors.feature",
    "features/watched_authors_series.feature",
    "features/log_journal.feature",
    "features/log_card_buttons.feature",
    "features/log_card.feature",
    "features/watched_button_ids.feature",
)


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def messenger() -> FakeMessenger:
    return FakeMessenger()


@pytest.fixture
def parts(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    clock: FakeClock,
    ids: SequentialIds,
) -> Watched:
    return watched(uow, messenger, clock, ids)


@pytest.fixture
def chat(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    ids: SequentialIds,
    clock: FakeClock,
    parts: Watched,
) -> HandleChatMessage:
    return HandleChatMessage(
        start_search=StartSearch(
            messenger=messenger,
            queue=queue,
            ids=ids,
            clock=clock,
        ),
        now_list=NowList(
            streamer=FakeStreamer(clock),
            downloads=FakeDownloads(),
            messenger=messenger,
            queue=queue,
            clock=clock,
        ),
        watched_list=parts.listing,
        watched_notes=parts.notes,
        log_view=parts.log,
        waitlist=wait_list(uow, messenger),
        find_question=FindQuestion(uow=uow, questioner=messenger, clock=clock),
        series_list=series_list(uow, messenger),
        uow=uow,
        messenger=messenger,
        access_log=LoggingAccessLog(),
        version="test",
        ids=SequentialIds(start=500),
    )


@pytest.fixture
def clicks(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    clock: FakeClock,
    parts: Watched,
) -> HandleChatClick:
    streamer = FakeStreamer(clock)
    downloads = FakeDownloads()
    return HandleChatClick(
        search_clicks=SearchClicks(
            uow=uow,
            messenger=messenger,
            clock=clock,
            queue=queue,
            owned=OwnedLookup(streamer=streamer, downloads=downloads),
            streamer=streamer,
            ids=SequentialIds(start=900),
            waiting=add_to_waitlist(uow, messenger, clock, SequentialIds(start=950)),
        ),
        download_clicks=DownloadClicks(
            queue=queue,
            downloads=downloads,
            messenger=messenger,
            clock=clock,
        ),
        now_clicks=NowClicks(
            streamer=streamer,
            messenger=messenger,
            queue=queue,
            clock=clock,
            listing=NowList(
                streamer=streamer,
                downloads=downloads,
                messenger=messenger,
                queue=queue,
                clock=clock,
            ),
        ),
        wait_clicks=wait_clicks(uow, messenger, queue, clock, SequentialIds(start=800)),
        watched_clicks=parts.clicks,
        series_list=series_list(uow, messenger),
        uow=uow,
        messenger=messenger,
        access_log=LoggingAccessLog(),
        version="test",
        ids=SequentialIds(start=600),
    )


def current(messenger: FakeMessenger) -> tuple[str, tuple[tuple[Button, ...], ...]]:
    """Останнє надіслане повідомлення з усіма його редагуваннями: текст і кнопки."""
    assert messenger.sent, "нічого не надіслано"
    message = messenger.sent[-1]
    body, buttons = message.text, message.buttons
    for sent, change in messenger.edits:
        if sent.id == f"{messenger.id_prefix}{len(messenger.sent)}":
            body = body if change.text is None else change.text
            buttons = buttons if change.buttons is None else change.buttons
    return body, buttons


def _at(stamp: str) -> datetime:
    return datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)


@pytest.fixture
def record(uow: UnitOfWorkFactory, ids: SequentialIds) -> RecordPlayback:
    return RecordPlayback(uow=uow, ids=ids)


def _movie(
    portal: BlockingPortal,
    record: RecordPlayback,
    title: str,
    year: int | None,
    at: datetime,
) -> None:
    portal.call(
        record.execute,
        PlaybackEvent(
            notification_type="PlaybackStop",
            item_type="Movie",
            played_to_completion=True,
            name=title,
            year=year,
            at=at,
        ),
    )


def _view(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    title: str,
    *,
    downloaded: bool,
    who: str = "1002",
    quality: str = "1080p",
    series: bool = False,
) -> None:
    async def add() -> None:
        async with uow() as tx:
            user = await tx.users.find_by_chat_user_id(ChatUserId(who))
            assert user is not None
            count = await tx.session.scalar(text("SELECT count(*) FROM views"))
            await tx.viewing.add_view(
                View(
                    id=UUID(int=10_000 + int(count or 0)),
                    user_id=user.id,
                    title=title,
                    quality=quality,
                    tracker="Toloka",
                    info_hash="0" * 40,
                    watched_at=clock.now(),
                    downloaded=downloaded,
                    series=series,
                )
            )
            await tx.commit()

    portal.call(add)


@given(parsers.parse('в базі є людина чату "{chat_user_id}" з роллю "{role}"'))
def person(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    ids: SequentialIds,
    chat_user_id: str,
    role: str,
) -> None:
    entry = ProvisionEntry(ChatUserId(chat_user_id), Role(role))
    portal.call(ProvisionUsers(uow=uow, ids=ids).execute, [entry])


@given(parsers.parse('бот дає повідомленням id, що починаються з "{prefix}"'))
def message_ids(messenger: FakeMessenger, prefix: str) -> None:
    messenger.id_prefix = prefix


@given(parsers.parse('людина "{who}" поставила на стрім "{title}"'))
def streamed(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    who: str,
    title: str,
) -> None:
    assert who == "1002"
    _view(portal, uow, clock, title, downloaded=False)


@given(parsers.parse('людина "{who}" поставила на скачування "{title}"'))
def downloading(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    who: str,
    title: str,
) -> None:
    assert who == "1002"
    _view(portal, uow, clock, title, downloaded=True)


@given(parsers.parse('людина "{who}" додала стрім "{title}" в якості "{quality}"'))
@when(parsers.parse('людина "{who}" додала стрім "{title}" в якості "{quality}"'))
def added_stream(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    who: str,
    title: str,
    quality: str,
) -> None:
    _view(portal, uow, clock, title, downloaded=False, who=who, quality=quality)


@given(parsers.parse('людина "{who}" додала скачування "{title}" в якості "{quality}"'))
@when(parsers.parse('людина "{who}" додала скачування "{title}" в якості "{quality}"'))
def added_download(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    who: str,
    title: str,
    quality: str,
) -> None:
    _view(portal, uow, clock, title, downloaded=True, who=who, quality=quality)


def _full_facts(audio: tuple[AudioFacts, ...], subtitles: int) -> FileFacts:
    return FileFacts(
        duration=9480,
        video=VideoFacts(
            codec="hevc",
            width=3840,
            height=2160,
            hdr="Dolby Vision P8",
            frame_rate=24.0,
            bitrate=25_000_000,
        ),
        audio=audio,
        subtitles=tuple(SubtitleFacts("ukr", "srt") for _ in range(subtitles)),
    )


def _add_full(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    who: str,
    title: str,
    *,
    downloaded: bool,
    file: FileFacts,
) -> None:
    async def add() -> None:
        async with uow() as tx:
            user = await tx.users.find_by_chat_user_id(ChatUserId(who))
            assert user is not None
            view_id = UUID(int=20_000)
            await tx.viewing.add_view(
                View(
                    id=view_id,
                    user_id=user.id,
                    title=title,
                    quality="4K Dolby Vision · WEB-DL",
                    tracker="Toloka",
                    info_hash="a" * 40,
                    watched_at=clock.now(),
                    downloaded=downloaded,
                    size=20_000_000_000 if downloaded else 0,
                    original_title="Dune.2021.2160p.WEB-DL.DV.Ukr",
                    release_size=20_000_000_000,
                    seeders=100,
                    leechers=7,
                    advice="🟢 стрім",
                    check_verdict="✅ стрім ок",
                    file=file,
                )
            )
            if downloaded:
                await tx.viewing.finish_download(
                    view_id, DownloadResult(True, 3600.0, 10.0, 40.0)
                )
                await tx.viewing.set_remux_result("a" * 40, "done")
            else:
                await tx.viewing.set_peak_speed(view_id, 40.0)
            await tx.commit()

    portal.call(add)


@given(
    parsers.re(
        r'людина "(?P<who>[^"]+)" додала (?P<way>стрім|скачування) "(?P<title>[^"]+)" '
        r"з усіма даними роздачі$"
    )
)
def added_full(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    who: str,
    way: str,
    title: str,
) -> None:
    audio = (
        AudioFacts("ukr", "eac3", 6, 640_000, "Дубляж"),
        AudioFacts("eng", "aac", 2),
    )
    _add_full(
        portal,
        uow,
        clock,
        who,
        title,
        downloaded=way == "скачування",
        file=_full_facts(audio, 1),
    )


@given(parsers.parse('людина "{who}" додала стрім "{title}" з доріжками Atmos і DTS:X'))
def added_spatial(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    who: str,
    title: str,
) -> None:
    audio = (
        AudioFacts("eng", "truehd", 8, spatial="Dolby Atmos"),
        AudioFacts("eng", "dts", 8, spatial="DTS:X"),
        AudioFacts("ukr", "ac3", 6),
    )
    _add_full(
        portal, uow, clock, who, title, downloaded=False, file=_full_facts(audio, 0)
    )


@given(
    parsers.parse('людина "{who}" додала стрім "{title}" з {count:d} аудіодоріжками')
)
def added_many_tracks(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    who: str,
    title: str,
    count: int,
) -> None:
    audio = tuple(
        AudioFacts("ukr", "eac3", 6, 640_000, f"Доріжка {n}") for n in range(count)
    )
    _add_full(
        portal, uow, clock, who, title, downloaded=False, file=_full_facts(audio, 5)
    )


@given(parsers.parse("додано {count:d} стрімів"))
def many_streams(
    portal: BlockingPortal, uow: UnitOfWorkFactory, clock: FakeClock, count: int
) -> None:
    for number in range(1, count + 1):
        clock.advance(timedelta(minutes=1))
        _view(portal, uow, clock, f"Фільм {number:02d}", downloaded=False)


@given(
    parsers.parse("додано {count:d} стрімів із назвою й якістю по {size:d} символів")
)
def long_streams(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    count: int,
    size: int,
) -> None:
    for _ in range(count):
        clock.advance(timedelta(minutes=1))
        _view(
            portal,
            uow,
            clock,
            "Н" * size,
            downloaded=False,
            quality="я" * size,
        )


@given(
    parsers.re(
        r'людина "(?P<who>[^"]+)" поставила (?P<what>фільм|серіал) "(?P<title>[^"]+)" '
        r'на (?P<way>стрім|скачування) о "(?P<at>[^"]+)"$'
    )
)
def added_at(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    who: str,
    what: str,
    title: str,
    way: str,
    at: str,
) -> None:
    _view(
        portal,
        uow,
        FakeClock(_at(at)),
        title,
        downloaded=way == "скачування",
        who=who,
        series=what == "серіал",
    )


@given(parsers.parse('людина "{who}" додала й переглянула {count:d} фільмів'))
def added_and_watched(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    record: RecordPlayback,
    clock: FakeClock,
    who: str,
    count: int,
) -> None:
    for number in range(1, count + 1):
        clock.advance(timedelta(minutes=1))
        title = f"Фільм {number:02d}"
        _view(portal, uow, clock, title, downloaded=False, who=who)
        _movie(portal, record, title, None, clock.now())


@given(parsers.parse('запис "{title}" зроблено ще з каналу "{channel}"'))
def view_from_channel(
    portal: BlockingPortal, uow: UnitOfWorkFactory, title: str, channel: str
) -> None:
    async def save() -> None:
        async with uow() as tx:
            saved = await tx.session.scalar(
                text(
                    "UPDATE views SET channel = :channel WHERE title = :title"
                    " RETURNING id"
                ),
                {"channel": channel, "title": title},
            )
            assert saved is not None
            await tx.commit()

    portal.call(save)


@given(parsers.parse('в історії є запис "{title}" без автора'))
def old_movie_entry(portal: BlockingPortal, uow: UnitOfWorkFactory, title: str) -> None:
    _old_entry(portal, uow, f"movie|old|{title}", title, season=None)


@given(
    parsers.parse('в історії є запис сезону {season:d} серіалу "{series}" без автора')
)
def old_season_entry(
    portal: BlockingPortal, uow: UnitOfWorkFactory, season: int, series: str
) -> None:
    _old_entry(portal, uow, f"season|{series}|{season}", series, season=season)


def _old_entry(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    key: str,
    title: str,
    *,
    season: int | None,
) -> None:
    """Запис, зроблений до появи авторів."""

    async def add() -> None:
        async with uow() as tx:
            await tx.played.add(
                Played(
                    id=UUID(int=30_000),
                    key=key,
                    kind="movie" if season is None else "season",
                    title=title,
                    year=None,
                    season=season,
                    last_episode=None if season is None else 1,
                    played_at=_at("2026-01-01 08:00"),
                )
            )
            await tx.commit()

    portal.call(add)


@given(
    parsers.parse(
        'серію {episode:d} сезону {season:d} серіалу "{series}" {year:d} року '
        'додивились до кінця "{at}"'
    )
)
def episode_of_year_finished(
    portal: BlockingPortal,
    record: RecordPlayback,
    episode: int,
    season: int,
    series: str,
    year: int,
    at: str,
) -> None:
    _episode(portal, record, series, season, episode, at, year=year)


@given(parsers.parse('фільм "{title}" {year:d} додивились до кінця "{at}"'))
def movie_finished(
    portal: BlockingPortal, record: RecordPlayback, title: str, year: int, at: str
) -> None:
    _movie(portal, record, title, year, _at(at))


@given(parsers.parse('фільм "{title}" додивились до кінця'))
def movie_finished_now(
    portal: BlockingPortal, record: RecordPlayback, clock: FakeClock, title: str
) -> None:
    _movie(portal, record, title, None, clock.now())


@given(
    parsers.parse(
        'серію {episode:d} сезону {season:d} серіалу "{series}" додивились до кінця "{at}"'
    )
)
@when(
    parsers.parse(
        'серію {episode:d} сезону {season:d} серіалу "{series}" додивились до кінця "{at}"'
    )
)
def episode_finished(
    portal: BlockingPortal,
    record: RecordPlayback,
    episode: int,
    season: int,
    series: str,
    at: str,
) -> None:
    _episode(portal, record, series, season, episode, at)


def _episode(
    portal: BlockingPortal,
    record: RecordPlayback,
    series: str,
    season: int,
    episode: int,
    at: str,
    *,
    year: int | None = None,
) -> None:
    portal.call(
        record.execute,
        PlaybackEvent(
            notification_type="PlaybackStop",
            item_type="Episode",
            played_to_completion=True,
            name=f"Серія {episode}",
            year=year,
            series_name=series,
            season=season,
            episode=episode,
            at=_at(at),
        ),
    )


@given(parsers.parse("переглянуто {count:d} фільмів"))
def many_views(
    portal: BlockingPortal, record: RecordPlayback, clock: FakeClock, count: int
) -> None:
    for number in range(1, count + 1):
        clock.advance(timedelta(minutes=1))
        _movie(portal, record, f"Фільм {number:02d}", None, clock.now())


@given(
    parsers.parse(
        "переглянуто {count:d} фільмів із назвою й нотаткою по {size:d} символів"
    )
)
def long_views(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    count: int,
    size: int,
) -> None:
    async def add() -> None:
        async with uow() as tx:
            for number in range(count):
                clock.advance(timedelta(minutes=1))
                played = Played(
                    id=UUID(int=20_000 + number),
                    key=f"movie|long|{number}",
                    kind="movie",
                    title="Н" * size,
                    year=2021,
                    season=None,
                    last_episode=None,
                    played_at=clock.now(),
                )
                await tx.played.add(played)
                # Нотатка спільна для тайтла, тож усі записи ділять одну.
                await played_notes().write(tx, played, "т" * size)
            await tx.commit()

    portal.call(add)


def _write(
    portal: BlockingPortal, chat: HandleChatMessage, person: ChatPerson, message: str
) -> None:
    portal.call(chat.execute, person, message)


@given(parsers.re(r'людина "(?P<who>[^"]+)" пише "(?P<message>[^"]*)"$'))
@when(parsers.re(r'людина "(?P<who>[^"]+)" пише "(?P<message>[^"]*)"$'))
def writes(
    portal: BlockingPortal, chat: HandleChatMessage, who: str, message: str
) -> None:
    _write(portal, chat, ChatPerson(who), message)


@given(parsers.parse('людина "{who}" відповідає "{message}"'))
@when(parsers.parse('людина "{who}" відповідає "{message}"'))
def replies_to_question(
    portal: BlockingPortal,
    chat: HandleChatMessage,
    messenger: FakeMessenger,
    who: str,
    message: str,
) -> None:
    """Відповідь на останнє запитання бота."""
    question = messenger.questions[-1]
    portal.call(partial(chat.execute, ChatPerson(who), message, reply_to=question))


@given(parsers.parse('людина "{who}" на імʼя "{name}" пише "{message}"'))
@when(parsers.parse('людина "{who}" на імʼя "{name}" пише "{message}"'))
def writes_named(
    portal: BlockingPortal,
    chat: HandleChatMessage,
    who: str,
    name: str,
    message: str,
) -> None:
    _write(portal, chat, ChatPerson(who, name), message)


def _click(
    portal: BlockingPortal, clicks: HandleChatClick, who: str, data: object
) -> None:
    portal.call(clicks.execute, ChatPerson(who), data)


@given(parsers.parse('людина "{who}" тисне під списком "{label}"'))
@when(parsers.parse('людина "{who}" тисне під списком "{label}"'))
def presses(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    who: str,
    label: str,
) -> None:
    _, keyboard = current(messenger)
    found = [b for row in keyboard for b in row if b.text == label]
    assert found, f"кнопки «{label}» нема"
    _click(portal, clicks, who, {"action": found[0].action.value, **found[0].args})


@when(parsers.parse('людина "{who}" натискає дані {data}'))
def presses_data(
    portal: BlockingPortal, clicks: HandleChatClick, who: str, data: str
) -> None:
    _click(portal, clicks, who, json.loads(data))


@when(parsers.parse('людина "{who}" викликає нотатку до "{title}" напряму'))
def calls_note(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    engine: AsyncEngine,
    who: str,
    title: str,
) -> None:
    view_id = _scalar(portal, engine, "SELECT id FROM played WHERE title = :t", t=title)
    assert isinstance(view_id, UUID)
    _click(portal, clicks, who, {"action": "note", "v": view_id.hex})


def _scalar(
    portal: BlockingPortal, engine: AsyncEngine, query: str, **params: str
) -> object:
    async def run() -> object:
        async with engine.connect() as conn:
            return (await conn.execute(text(query), params)).scalar_one()

    return portal.call(run)


@then(parsers.parse('останнє повідомлення каже "{fragment}"'))
def says(messenger: FakeMessenger, fragment: str) -> None:
    body, _ = current(messenger)
    assert fragment in body


@then(parsers.parse('останнє повідомлення не каже "{fragment}"'))
def does_not_say(messenger: FakeMessenger, fragment: str) -> None:
    body, _ = current(messenger)
    assert fragment not in body


@then("під повідомленням нема кнопок")
def no_buttons(messenger: FakeMessenger) -> None:
    assert current(messenger)[1] == ()


@then(parsers.re(r"кнопки під повідомленням: (?P<labels>.+)$"))
def buttons_are(messenger: FakeMessenger, labels: str) -> None:
    found = [b.text for row in current(messenger)[1] for b in row]
    assert found == [label.strip('"') for label in labels.split('", "')]
    # Межа клавіатури: до 5 рядків по 3 кнопки.
    keyboard = current(messenger)[1]
    assert len(keyboard) <= 5
    assert all(len(row) <= 3 for row in keyboard)


@then(parsers.parse('у списку записи з {first:d} по {last:d}, найновіший — "{newest}"'))
def page_is(messenger: FakeMessenger, first: int, last: int, newest: str) -> None:
    lines = current(messenger)[0].splitlines()
    numbers = [
        int(line.split(".")[0]) for line in lines if line.split(".")[0].isdigit()
    ]
    assert numbers == list(range(first, last + 1))
    assert lines[0] == f"{first}. {newest}"


@then(parsers.parse('картка містить "{char}" {count:d} разів поспіль'))
def card_has_run(messenger: FakeMessenger, char: str, count: int) -> None:
    assert char * count in current(messenger)[0]


@then(parsers.parse("показаних і прихованих рядків доріжок разом {total:d}"))
def tracks_accounted(messenger: FakeMessenger, total: int) -> None:
    lines = current(messenger)[0].splitlines()
    shown = [line for line in lines if re.match(r"\s+\d+\. ", line)]
    hidden = [line for line in lines if line.startswith("Приховано рядків: ")]
    assert len(hidden) == 1
    assert 0 < len(shown) < total
    assert len(shown) + int(hidden[0].split(": ")[1]) == total


@then("нових повідомлень не було")
def same_message(messenger: FakeMessenger) -> None:
    assert len(messenger.sent) == 1


@then(parsers.parse("повідомлення не довше {limit:d} символів"))
def fits(messenger: FakeMessenger, limit: int) -> None:
    body, _ = current(messenger)
    title = messenger.sent[-1].title
    # Telegram рахує довжину в UTF-16.
    assert len(f"{title}\n{body}".encode("utf-16-le")) // 2 <= limit


@then(parsers.parse("в історії {count:d} записів"))
def history_size(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    assert _scalar(portal, engine, "SELECT count(*) FROM views") == count


@then(parsers.re(r'нотатка "(?P<title>[^"]+)" — "(?P<note>[^"]*)"$'))
def note_is(portal: BlockingPortal, engine: AsyncEngine, title: str, note: str) -> None:
    assert read_text(portal, engine, title) == note


@when(parsers.parse('на борді тайтлу "{title}" записали нотатку "{note}"'))
def board_writes(
    portal: BlockingPortal, engine: AsyncEngine, title: str, note: str
) -> None:
    async def save() -> None:
        notes = notes_of(engine)
        await notes.save(await id_of(notes, title), note, 0)

    portal.call(save)


@then(parsers.parse('на борді в тайтла "{title}" нотатка "{note}"'))
def board_reads(
    portal: BlockingPortal, engine: AsyncEngine, title: str, note: str
) -> None:
    assert read_text(portal, engine, title) == note


@then(parsers.parse('в останньому повідомленні {count:d} рази "{text}"'))
def repeated(messenger: FakeMessenger, count: int, text: str) -> None:
    body, _ = current(messenger)
    assert body.count(text) == count


@then(parsers.parse('автор запису "{title}" — "{author}"'))
def author_is(
    portal: BlockingPortal, engine: AsyncEngine, title: str, author: str
) -> None:
    query = (
        "SELECT t.chat_user_id FROM played p "
        "JOIN telegram_users t ON t.user_id = p.added_by WHERE p.title = :t"
    )
    assert _scalar(portal, engine, query, t=title) == author


@then(parsers.parse('запис "{title}" без автора'))
def no_author(portal: BlockingPortal, engine: AsyncEngine, title: str) -> None:
    query = "SELECT count(added_by) FROM played WHERE title = :t"
    assert _scalar(portal, engine, query, t=title) == 0


@then(parsers.parse('шукали "{query}"'))
def searched(messenger: FakeMessenger, query: str) -> None:
    assert messenger.sent[-1].title.startswith("🔎")
    assert messenger.sent[-1].text == f"Зрозумів, шукаю {query}"


@then("пошуку не було")
def no_search(portal: BlockingPortal, engine: AsyncEngine) -> None:
    query = "SELECT count(*) FROM jobs WHERE kind = 'search'"
    assert _scalar(portal, engine, query) == 0
