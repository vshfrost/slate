"""Кроки для features/board_title.feature."""

import socket
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.testclient import TestClient

from application.board.remove import RemoveMode
from application.download.remove import (
    DOWNLOAD_REMOVE_JOB,
    DownloadClicks,
    RemoveDownload,
)
from application.now.remove import STREAM_REMOVE_JOB, RemoveStream
from application.ports.job_queue import JobQueue
from application.ports.playback import Found, Transcoding
from application.ports.played import Played
from application.ports.remux import Remux
from application.ports.series import SeriesWatch
from application.ports.viewing import SeasonProgress, View
from application.ports.wall import WallSeries
from bootstrap.api import create_app
from bootstrap.settings import Settings
from domain.identity.access import Action
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.identity.role import Role
from domain.identity.user import ChatUserId, User
from domain.releases.download_problem import TorrentState
from domain.releases.file_facts import AudioFacts, FileFacts, SubtitleFacts, VideoFacts
from domain.releases.remux import RemuxState
from domain.viewing.download_result import DownloadResult
from domain.works.work import Work
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.library.downloads import FilesystemDownloadsFolder
from infrastructure.library.strm import FilesystemStrmLibrary
from tests.support.clock import FakeClock
from tests.support.library import FakeMediaServer
from tests.support.messenger import FakeMessenger
from tests.support.playback import FakePlayback
from tests.support.search import FakeCatalog
from tests.support.torrents import FakeDownloads, FakeStreamer, info_hash_of

scenarios(
    "features/board_title.feature",
    "features/board_play.feature",
    "features/board_title_series.feature",
    "features/board_series_follow.feature",
    "features/board_series_follow_held.feature",
    "features/board_progress.feature",
    "features/board_remove.feature",
)

_DEFAULT_USER = UserId(UUID(int=1))


@dataclass
class World:
    response: Any = None
    works: dict[str, UUID] = field(default_factory=dict)
    users: dict[str, UserId] = field(default_factory=dict)
    tmdb: dict[str, int] = field(default_factory=dict)
    counter: int = 0

    def next_id(self) -> UUID:
        self.counter += 1
        return UUID(int=0xB000 + self.counter)


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def uow(engine: Any) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def streamer(clock: FakeClock) -> FakeStreamer:
    return FakeStreamer(clock)


@pytest.fixture
def downloads() -> FakeDownloads:
    return FakeDownloads()


@pytest.fixture
def playback() -> FakePlayback:
    return FakePlayback()


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    clock: FakeClock,
    playback: FakePlayback,
) -> Iterator[TestClient]:
    # Зовнішні сервіси — фейки: мережі в BDD нема.
    monkeypatch.setattr("bootstrap.container.build_catalog", lambda *_: FakeCatalog())
    monkeypatch.setattr("bootstrap.container.TorrServer", lambda **_: streamer)
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: downloads
    )
    monkeypatch.setattr("bootstrap.container.JellyfinPlayback", lambda **_: playback)
    monkeypatch.setattr(socket, "gethostname", lambda: "slate-box")
    monkeypatch.setattr("bootstrap.container.SystemClock", lambda: clock)
    settings = Settings(
        environment="test",
        database_url=SecretStr(database_url),
        lan_ip="192.168.1.20",
    )
    # `with` запускає lifespan, який закриває пул з'єднань застосунку.
    with TestClient(
        create_app(settings), base_url="http://192.168.1.20:8000"
    ) as client:
        yield client


def _at(stamp: str) -> datetime:
    return datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)


def _work(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    year: int,
    kind: str,
) -> UUID:
    if title in world.works:
        return world.works[title]
    work_id = world.next_id()
    # Серіал має id TMDB, за яким оновлюється його статус.
    tmdb_id = 5000 + world.counter if kind == "tv" else None
    if tmdb_id is not None:
        world.tmdb[title] = tmdb_id

    async def add() -> None:
        async with uow() as tx:
            await tx.works.add(
                Work(
                    id=work_id,
                    kind="tv" if kind == "tv" else "movie",
                    title=title,
                    year=year,
                    tmdb_id=tmdb_id,
                )
            )
            await tx.commit()

    portal.call(add)
    world.works[title] = work_id
    return work_id


def _user(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, name: str
) -> UserId:
    if name in world.users:
        return world.users[name]
    user_id = UserId(world.next_id())

    async def add() -> None:
        async with uow() as tx:
            await tx.users.add(
                User(
                    id=user_id,
                    chat_user_id=ChatUserId(f"chat-{len(world.users)}"),
                    role=Role.ADMIN,
                ),
                name=name,
            )
            await tx.commit()

    portal.call(add)
    world.users[name] = user_id
    return user_id


_FULL_FILE = FileFacts(
    duration=9300,
    video=VideoFacts(
        codec="hevc", width=3840, height=2160, hdr="HDR10", frame_rate=23.976,
        bitrate=45_000_000,
    ),
    audio=(
        AudioFacts(language="UA", codec="ac3", channels=6, bitrate=640_000),
        AudioFacts(
            language="EN", codec="truehd", channels=8, spatial="Dolby Atmos"
        ),
    ),
    subtitles=(SubtitleFacts(language="UA", format="srt"),),
)  # fmt: skip
_NO_SUBTITLES = FileFacts(
    duration=6000,
    video=VideoFacts(codec="h264", width=1920, height=1080, hdr="SDR"),
    audio=(AudioFacts(language="UA", codec="aac", channels=2),),
    subtitles=(),
)


def _view(
    world: World,
    *,
    link: str,
    title: str,
    at: str,
    work_id: UUID,
    series: bool,
    options: list[str],
    user: UserId,
) -> View:
    full = "повні дані" in options
    channel = next(
        (Channel(o.split()[1]) for o in options if o.startswith("канал ")), None
    )
    nothing = "без даних про роздачу" in options

    def option(prefix: str) -> str | None:
        found = (o for o in options if o.startswith(prefix + " "))
        return next((o.removeprefix(prefix + " ").strip('"') for o in found), None)

    name = option("назва на трекері")
    size = option("розмір")
    seeders = option("сіди")
    languages = option("мови")
    return View(
        id=world.next_id(),
        user_id=user,
        title=title,
        quality="" if nothing else "2160p" if full else "1080p",
        tracker="" if nothing else "Toloka",
        info_hash="" if "без hash" in options else info_hash_of(link),
        watched_at=_at(at),
        series=series,
        work_id=work_id,
        downloaded=full or "скачування" in options,
        channel=channel,
        original_title="Dune.2021.2160p.UHD.BluRay" if full else name,
        release_size=58_000_000_000 if full else int(size) if size else None,
        seeders=12 if full else int(seeders) if seeders else None,
        audio_languages=None if languages is None else tuple(languages.split("+")),
        leechers=3 if full else None,
        advice="брати" if full else None,
        check_verdict="файл у порядку" if full else None,
        file=_FULL_FILE
        if full
        else _NO_SUBTITLES
        if "файл без субтитрів" in options
        else None,
    )


def _add(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    *,
    link: str,
    title: str,
    year: int,
    at: str,
    options: str,
    series: bool,
) -> None:
    work_id = _work(portal, uow, world, title, year, "tv" if series else "movie")
    parts = [part.strip() for part in options.split(",") if part.strip()]
    author = next((p for p in parts if p.startswith("автор ")), None)
    user = (
        _DEFAULT_USER
        if author is None
        else _user(portal, uow, world, author.split('"')[1])
    )
    view = _view(
        world,
        link=link,
        title=title,
        at=at,
        work_id=work_id,
        series=series,
        options=parts,
        user=user,
    )

    async def add() -> None:
        async with uow() as tx:
            await tx.viewing.add_view(view)
            if "повні дані" in parts:
                await tx.viewing.finish_download(
                    view.id,
                    DownloadResult(
                        complete=True,
                        seconds=5400,
                        average_mbps=35.2,
                        peak_mbps=41.5,
                    ),
                )
                await tx.viewing.set_remux_result(view.info_hash, "clean")
            await tx.commit()

    portal.call(add)


_OPTIONS = r"(?: — (?P<options>.+))?"


@given(parsers.parse('записи журналу зроблено ще з каналу "{channel}"'))
def views_from_channel(
    portal: BlockingPortal, uow: UnitOfWorkFactory, channel: str
) -> None:
    async def save() -> None:
        async with uow() as tx:
            await tx.session.execute(
                text("UPDATE views SET channel = :channel"), {"channel": channel}
            )
            await tx.commit()

    portal.call(save)


@given(
    parsers.re(
        r'роздача "(?P<link>[^"]+)" додана як "(?P<title>[^"]+)" (?P<year>\d+) '
        r'"(?P<at>[^"]+)"' + _OPTIONS
    ),
    converters={"year": int},
)
def movie_added(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    title: str,
    year: int,
    at: str,
    options: str | None,
) -> None:
    _add(
        portal, uow, world, link=link, title=title, year=year, at=at,
        options=options or "", series=False,
    )  # fmt: skip


@given(
    parsers.re(
        r'роздача "(?P<link>[^"]+)" додана як серіал "(?P<title>[^"]+)" '
        r'(?P<year>\d+) "(?P<at>[^"]+)"' + _OPTIONS
    ),
    converters={"year": int},
)
def series_added(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    title: str,
    year: int,
    at: str,
    options: str | None,
) -> None:
    _add(
        portal, uow, world, link=link, title=title, year=year, at=at,
        options=options or "", series=True,
    )  # fmt: skip


@given(parsers.parse('у твору "{title}" є копія постера'))
def has_poster(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str
) -> None:
    async def save() -> None:
        async with uow() as tx:
            await tx.works.save_poster(world.works[title], b"full", b"small")
            await tx.commit()

    portal.call(save)


@given(parsers.parse('у TorrServer є торент "{name}"'))
def torrserver_has(streamer: FakeStreamer, name: str) -> None:
    streamer.torrents[info_hash_of(name)] = name


@given("TorrServer не відповідає")
def torrserver_down(streamer: FakeStreamer) -> None:
    streamer.down = True


@given(parsers.parse('у історії переглянуто фільм "{title}" {year:d} "{at}"'))
def played_movie(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    year: int,
    at: str,
) -> None:
    played = Played(
        id=world.next_id(),
        key=f"movie:{title}:{at}",
        kind="movie",
        title=title,
        year=year,
        season=None,
        last_episode=None,
        played_at=_at(at),
    )

    async def add() -> None:
        async with uow() as tx:
            await tx.played.add(played)
            await tx.commit()

    portal.call(add)


@when(parsers.parse('відкривають картку "{title}"'))
def open_card(client: TestClient, world: World, title: str) -> None:
    wall = client.get("/board/titles").json()["items"]
    found = [item for item in wall if item["title"] == title]
    assert len(found) == 1, [item["title"] for item in wall]
    world.response = client.get(f"/board/titles/{found[0]['id']}")


@when(parsers.parse('відкривають картку за id "{title_id}"'))
def open_card_by_id(client: TestClient, world: World, title_id: str) -> None:
    world.response = client.get(f"/board/titles/{title_id}")


@then(parsers.parse("відповідь {status:d}"))
def status_is(world: World, status: int) -> None:
    assert world.response.status_code == status, world.response.text


def _card(world: World) -> dict[str, Any]:
    assert world.response.status_code == 200, world.response.text
    card: dict[str, Any] = world.response.json()
    return card


def _release(world: World, number: int) -> dict[str, Any]:
    releases = _card(world)["releases"]
    assert len(releases) >= number, releases
    release: dict[str, Any] = releases[number - 1]
    return release


@then(parsers.re(r'тайтл "(?P<title>[^"]+)"(?: (?P<year>\d+))?, (?P<state>.+)'))
def title_state(world: World, title: str, year: str | None, state: str) -> None:
    card = _card(world)
    assert card["title"] == title
    if year is not None:
        assert card["year"] == int(year)
    flags = {
        "доступний": card["available"],
        "переглянутий": card["watched"],
    }
    assert flags[state] is True, card


@then(parsers.parse('у роздачі {number:d} якість "{quality}"'))
def quality_is(world: World, number: int, quality: str) -> None:
    assert _release(world, number)["quality"] == quality


@then(parsers.parse("у роздачі {number:d} мови аудіо: {languages}"))
def languages_are(world: World, number: int, languages: str) -> None:
    expected = [part.strip() for part in languages.split(",")]
    assert _release(world, number)["audio_languages"] == expected


@then(parsers.parse("у роздачі {number:d} мови аудіо невідомі"))
def languages_unknown(world: World, number: int) -> None:
    assert _release(world, number)["audio_languages"] is None


@then(
    parsers.parse(
        'у роздачі {number:d} відео: "{codec}" {width:d}×{height:d}, "{hdr}", '
        "{fps:g} к/с, {bitrate:d} біт/с"
    )
)
def video_is(
    world: World,
    number: int,
    codec: str,
    width: int,
    height: int,
    hdr: str,
    fps: float,
    bitrate: int,
) -> None:
    assert _release(world, number)["video"] == {
        "codec": codec,
        "width": width,
        "height": height,
        "hdr": hdr,
        "frame_rate": fps,
        "bitrate": bitrate,
    }


@then(
    parsers.parse(
        'у роздачі {number:d} аудіодоріжка {track:d}: "{language}" "{codec}" '
        '{channels:d} каналів, "{spatial}"'
    )
)
def audio_is(
    world: World,
    number: int,
    track: int,
    language: str,
    codec: str,
    channels: int,
    spatial: str,
) -> None:
    found = _release(world, number)["audio"][track - 1]
    assert (found["language"], found["codec"], found["channels"]) == (
        language,
        codec,
        channels,
    )
    assert found["spatial"] == spatial


@then(parsers.parse("у роздачі {number:d} аудіодоріжка {track:d} без Atmos і DTS:X"))
def audio_plain(world: World, number: int, track: int) -> None:
    assert _release(world, number)["audio"][track - 1]["spatial"] is None


@then(parsers.parse("у роздачі {number:d} аудіодоріжок {count:d}"))
def audio_count(world: World, number: int, count: int) -> None:
    assert len(_release(world, number)["audio"]) == count


@then(parsers.parse('у роздачі {number:d} субтитрів 1, перший "{lang}" "{fmt}"'))
def subtitles_first(world: World, number: int, lang: str, fmt: str) -> None:
    subtitles = _release(world, number)["subtitles"]
    assert len(subtitles) == 1
    assert (subtitles[0]["language"], subtitles[0]["format"]) == (lang, fmt)


@then(parsers.parse("у роздачі {number:d} субтитрів 0"))
def subtitles_empty(world: World, number: int) -> None:
    assert _release(world, number)["subtitles"] == []


@then(parsers.parse("у роздачі {number:d} тривалість {seconds:d} с"))
def duration_is(world: World, number: int, seconds: int) -> None:
    assert _release(world, number)["duration"] == seconds


@then(parsers.parse("у роздачі {number:d} розмір {size:d} байт"))
def size_is(world: World, number: int, size: int) -> None:
    assert _release(world, number)["size"] == size


@then(parsers.parse('у роздачі {number:d} назва роздачі "{name}"'))
def release_name_is(world: World, number: int, name: str) -> None:
    assert _release(world, number)["release_name"] == name


@then(parsers.parse('у роздачі {number:d} трекер "{tracker}"'))
def tracker_is(world: World, number: int, tracker: str) -> None:
    assert _release(world, number)["tracker"] == tracker


@then(parsers.parse('у роздачі {number:d} хеш за лінком "{link}"'))
def hash_is(world: World, number: int, link: str) -> None:
    assert _release(world, number)["hash"] == info_hash_of(link)


@then(parsers.parse('роздача {number:d} має хеш за лінком "{link}"'))
def release_hash_is(world: World, number: int, link: str) -> None:
    assert _release(world, number)["hash"] == info_hash_of(link)


@then(parsers.parse("у роздачі {number:d} роздають {seeders:d}, качають {leechers:d}"))
def peers_are(world: World, number: int, seeders: int, leechers: int) -> None:
    release = _release(world, number)
    assert (release["seeders"], release["leechers"]) == (seeders, leechers)


@then(parsers.parse('у роздачі {number:d} порада "{advice}"'))
def advice_is(world: World, number: int, advice: str) -> None:
    assert _release(world, number)["advice"] == advice


@then(parsers.parse('у роздачі {number:d} перевірка "{verdict}"'))
def check_is(world: World, number: int, verdict: str) -> None:
    assert _release(world, number)["check"] == verdict


@then(parsers.parse("у роздачі {number:d} швидкості {peak:g} і {average:g} Мбіт/с"))
def speeds_are(world: World, number: int, peak: float, average: float) -> None:
    release = _release(world, number)
    assert (release["peak_mbps"], release["average_mbps"]) == (peak, average)


@then(parsers.parse("у роздачі {number:d} скачування тривало {seconds:d} с, завершено"))
def download_is(world: World, number: int, seconds: int) -> None:
    release = _release(world, number)
    assert release["download_seconds"] == seconds
    assert release["download_complete"] is True


@then(parsers.parse('у роздачі {number:d} ремукс "{result}"'))
def remux_is(world: World, number: int, result: str) -> None:
    assert _release(world, number)["remux"] == result


_UNKNOWN = {
    "відео": "video",
    "аудіо": "audio",
    "субтитри": "subtitles",
    "тривалість": "duration",
    "розмір": "size",
    "назва роздачі": "release_name",
    "роздають": "seeders",
    "качають": "leechers",
    "порада": "advice",
    "перевірка": "check",
    "швидкості": "peak_mbps",
    "ремукс": "remux",
}


@then(parsers.parse("у роздачі {number:d} невідомо: {fields}"))
def unknown_fields(world: World, number: int, fields: str) -> None:
    release = _release(world, number)
    for name in (part.strip() for part in fields.split(",")):
        assert release[_UNKNOWN[name]] is None, name
    if "швидкості" in fields:
        assert release["average_mbps"] is None


@then(parsers.parse("у картці роздач {count:d}"))
def release_count(world: World, count: int) -> None:
    assert len(_card(world)["releases"]) == count


@then(parsers.parse("в історії {count:d} додавання"))
@then(parsers.parse("в історії {count:d} додавань"))
def history_count(world: World, count: int) -> None:
    assert len(_card(world)["history"]) == count


@then("історія по порядку:")
def history_is(world: World, datatable: list[list[str]]) -> None:
    expected = [
        {"at": at, "who": who, "channel": channel, "method": method}
        for at, who, channel, method in datatable[1:]
    ]
    actual = [
        {k: item[k] for k in ("at", "who", "channel", "method")}
        for item in _card(world)["history"]
    ]
    assert [{**e, "at": e["at"].replace("Z", "+00:00")} for e in expected] == [
        {**a, "at": datetime.fromisoformat(a["at"]).isoformat()} for a in actual
    ]


@then("в історії автор і канал невідомі")
def history_unknown(world: World) -> None:
    for item in _card(world)["history"]:
        assert item["who"] is None
        assert item["channel"] is None


@then(parsers.parse('походження "{origin}"'))
def origin_is(world: World, origin: str) -> None:
    assert _card(world)["origin"] == origin


@then("постер картки — повна копія slate")
def poster_full(world: World) -> None:
    poster = _card(world)["poster"]
    assert poster is not None
    assert poster.endswith("/poster")
    assert "small" not in poster


@then("у картки нема постера")
def poster_none(world: World) -> None:
    assert _card(world)["poster"] is None


@then(parsers.parse("недоступне: {sources}"))
def unavailable_is(world: World, sources: str) -> None:
    names = {"TorrServer": "torrserver", "qBittorrent": "qbittorrent"}
    expected = sorted(names[part.strip()] for part in sources.split(","))
    assert sorted(_card(world)["unavailable"]) == expected


@given(parsers.parse('серіал "{title}" ще виходить'))
def show_running(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str
) -> None:
    _set_running(portal, uow, world, title, running=True)


@given(parsers.parse('серіал "{title}" завершений'))
def show_ended(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str
) -> None:
    _set_running(portal, uow, world, title, running=False)


def _set_running(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    *,
    running: bool,
) -> None:
    async def save() -> None:
        async with uow() as tx:
            await tx.works.set_running(world.tmdb[title], running)
            await tx.commit()

    portal.call(save)


@given(
    parsers.parse(
        'у qBittorrent "{link}" {percent:d}%, швидкість {speed:d} байт/с, '
        'лишилось {eta:d} с, категорія "{category}"'
    )
)
@when(
    parsers.parse(
        'у qBittorrent "{link}" {percent:d}%, швидкість {speed:d} байт/с, '
        'лишилось {eta:d} с, категорія "{category}"'
    )
)
def qbit_with_eta(
    downloads: FakeDownloads,
    link: str,
    percent: int,
    speed: int,
    eta: int,
    category: str,
) -> None:
    downloads.put(
        info_hash_of(link), name=link, category=category,
        progress=percent / 100, speed=speed, eta=eta,
    )  # fmt: skip


@given(
    parsers.parse(
        'у qBittorrent "{link}" {percent:d}%, швидкість {speed:d} байт/с, '
        'час невідомий, категорія "{category}"'
    )
)
def qbit_unknown_eta(
    downloads: FakeDownloads, link: str, percent: int, speed: int, category: str
) -> None:
    downloads.put(
        info_hash_of(link), name=link, category=category,
        progress=percent / 100, speed=speed, eta=None,
    )  # fmt: skip


def _set_torrent(downloads: FakeDownloads, link: str, **changes: Any) -> None:
    key = info_hash_of(link)
    downloads.items[key] = replace(downloads.items[key], **changes)


@given(parsers.parse('qBittorrent повідомив про помилку торента "{link}"'))
def qbit_error(downloads: FakeDownloads, link: str) -> None:
    _set_torrent(downloads, link, state=TorrentState.ERROR)


@given(parsers.parse('файли "{link}" зникли з диска'))
def qbit_files_gone(downloads: FakeDownloads, link: str) -> None:
    _set_torrent(downloads, link, state=TorrentState.MISSING_FILES)


@given(parsers.parse('"{link}" без даних {seconds:d} с'))
def qbit_idle(downloads: FakeDownloads, link: str, seconds: int) -> None:
    _set_torrent(downloads, link, speed=0, idle_seconds=seconds)


@given(parsers.parse('"{link}" у стані qBittorrent "{state}" без даних {seconds:d} с'))
def qbit_idle_in_state(
    downloads: FakeDownloads, link: str, state: str, seconds: int
) -> None:
    _set_torrent(
        downloads, link, state=TorrentState(state), speed=0, idle_seconds=seconds
    )


@given("qBittorrent не відповідає")
def qbit_down(downloads: FakeDownloads) -> None:
    downloads.down = True


@given(parsers.parse('ремукс роздачі "{link}" у стані "{state}"'))
def remux_state(
    portal: BlockingPortal, uow: UnitOfWorkFactory, link: str, state: str
) -> None:
    async def save() -> None:
        async with uow() as tx:
            await tx.remuxes.save(
                Remux(info_hash=info_hash_of(link), state=RemuxState(state))
            )
            await tx.commit()

    portal.call(save)


@given(
    parsers.re(
        r'за роздачею "(?P<link>[^"]+)" стежимо: сезон (?P<season>\d+), '
        r"є (?P<have>\d+) з (?P<total>\d+)(?P<options>(?:, [^,]+)*)"
    ),
    converters={"season": int, "have": int, "total": int},
)
def watching(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    season: int,
    have: int,
    total: int,
    options: str,
) -> None:
    parts = [part.strip() for part in options.split(",") if part.strip()]
    fresh = next((p for p in parts if p.startswith("нових ")), "нових 0")
    now = datetime(2026, 3, 1, tzinfo=UTC)
    watch = SeriesWatch(
        id=world.next_id(),
        info_hash=info_hash_of(link),
        release_title=f"Рік S{season:02d} 2024 1080p",
        torrent_url="https://prowlarr.test/1/download?link=x",
        name="Рік",
        year=2024,
        season=season,
        have=have,
        total=total,
        added_at=now,
        changed_at=now,
        fresh=tuple(
            f"shows/Рік (2024)/Season {season:02d}/E{n:02d}.strm"
            for n in range(int(fresh.split()[1]))
        ),
        dead_at=now if "не оновлюється" in parts else None,
        indexer=next((p.split()[1] for p in parts if p.startswith("трекер ")), ""),
    )
    if "замінено magnet" in parts:
        watch = replace(watch, enabled=False, off_reason="replaced", torrent_url="")

    async def add() -> None:
        async with uow() as tx:
            await tx.series.add(watch)
            await tx.commit()

    portal.call(add)


@given(
    parsers.parse(
        'у історії переглянуто серіал "{title}" сезон {season:d} до серії {episode:d} "{at}"'
    )
)
def played_series(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    season: int,
    episode: int,
    at: str,
) -> None:
    played = Played(
        id=world.next_id(),
        key=f"season|{title}|{season}",
        kind="season",
        title=title,
        year=None,
        season=season,
        last_episode=episode,
        played_at=_at(at),
    )

    async def add() -> None:
        async with uow() as tx:
            await tx.played.add(played)
            await tx.commit()

    portal.call(add)


@given(parsers.parse('перестають стежити за роздачею "{link}"'))
@when(parsers.parse('перестають стежити за роздачею "{link}"'))
def unwatch(client: TestClient, world: World, link: str) -> None:
    world.response = client.post(f"/board/releases/{info_hash_of(link)}/unwatch")


@then(parsers.parse('тайтл "{title}" ще виходить'))
def title_running(world: World, title: str) -> None:
    card = _card(world)
    assert card["title"] == title
    assert card.get("running") is True, card


@then(parsers.parse('тайтл "{title}" не має позначки «ще виходить»'))
def title_not_running(world: World, title: str) -> None:
    card = _card(world)
    assert card["title"] == title
    assert card.get("running") is False, card


@then(parsers.parse('на стіні в "{title}" нема позначки «ще виходить»'))
def wall_has_no_mark(client: TestClient, title: str) -> None:
    items = [
        i for i in client.get("/board/titles").json()["items"] if i["title"] == title
    ]
    assert len(items) == 1
    assert "running" not in items[0]
    assert "series" not in items[0]


@then(
    parsers.re(
        r"у роздачі (?P<number>\d+) стан серіалу: сезон (?P<season>\d+), "
        r"є (?P<have>\d+) з (?P<total>\d+), нових (?P<new>\d+), "
        r"(?P<updating>оновлюється|не оновлюється)"
    ),
    converters={"number": int, "season": int, "have": int, "total": int, "new": int},
)
def series_state(
    world: World,
    number: int,
    season: int,
    have: int,
    total: int,
    new: int,
    updating: str,
) -> None:
    state = _release(world, number).get("series")
    assert state is not None, _release(world, number)
    assert {k: state.get(k) for k in ("season", "have", "total", "new", "stale")} == {
        "season": season,
        "have": have,
        "total": total,
        "new": new,
        "stale": updating == "не оновлюється",
    }


@then(parsers.parse("у роздачі {number:d} нема стану серіалу"))
def no_series_state(world: World, number: int) -> None:
    release = _release(world, number)
    assert "series" in release, release
    assert release["series"] is None, release


@then(parsers.parse('за роздачею "{link}" більше не стежимо'))
def no_longer_watched(
    portal: BlockingPortal, uow: UnitOfWorkFactory, link: str
) -> None:
    async def read() -> list[str]:
        async with uow() as tx:
            return [w.info_hash for w in await tx.series.all()]

    assert info_hash_of(link) not in portal.call(read)


@then(parsers.parse('торент "{link}" лишається у TorrServer'))
def torrent_stays(streamer: FakeStreamer, link: str) -> None:
    assert info_hash_of(link) in streamer.torrents
    assert streamer.removed == []


def _last_played(world: World) -> dict[str, Any] | None:
    last: dict[str, Any] | None = _card(world).get("last_played")
    return last


@then(
    parsers.re(
        r'востаннє переглянуто "(?P<at>[^"]+)", '
        r"(?:сезон (?P<season>\d+), серія (?P<episode>\d+)|без сезону й серії)"
    )
)
def last_played(world: World, at: str, season: str | None, episode: str | None) -> None:
    last = _last_played(world)
    assert last is not None, _card(world)
    assert datetime.fromisoformat(last["at"]) == _at(at)
    assert last["season"] == (None if season is None else int(season))
    assert last["episode"] == (None if episode is None else int(episode))


@then("нічого не переглянуто")
def nothing_played(world: World) -> None:
    card = _card(world)
    assert "last_played" in card, card
    assert card["last_played"] is None, card


@when("відкривають стіну")
def open_wall(client: TestClient, world: World) -> None:
    world.response = client.get("/board/titles")


@then(
    parsers.parse(
        "у роздачі {number:d} скачування: {percent:d}%, {speed:d} байт/с, "
        "лишилось {eta:d} с, ремукс нема"
    )
)
def download_without_remux(
    world: World, number: int, percent: int, speed: int, eta: int
) -> None:
    assert _release(world, number).get("download") == {
        "percent": percent, "speed": speed, "eta": eta, "remux": None,
        "problem": None,
    }  # fmt: skip


@then(
    parsers.parse(
        "у роздачі {number:d} скачування: {percent:d}%, {speed:d} байт/с, "
        'лишилось {eta:d} с, ремукс "{remux}"'
    )
)
def download_with_remux(
    world: World, number: int, percent: int, speed: int, eta: int, remux: str
) -> None:
    assert _release(world, number).get("download") == {
        "percent": percent, "speed": speed, "eta": eta, "remux": remux,
        "problem": None,
    }  # fmt: skip


@then(parsers.parse("у роздачі {number:d} час до кінця невідомий"))
def eta_unknown(world: World, number: int) -> None:
    download = _release(world, number).get("download")
    assert download is not None
    assert download["eta"] is None


@then(parsers.parse("у роздачі {number:d} скачування без проблеми"))
def download_without_problem(world: World, number: int) -> None:
    download = _release(world, number).get("download")
    assert download is not None
    assert "problem" in download
    assert download["problem"] is None


@then(parsers.parse('у роздачі {number:d} скачування з проблемою "{kind}": "{reason}"'))
def download_with_problem(world: World, number: int, kind: str, reason: str) -> None:
    download = _release(world, number).get("download")
    assert download is not None
    assert download.get("problem") == {"kind": kind, "reason": reason}


@then(parsers.parse("у роздачі {number:d} скачування нема"))
def no_download(world: World, number: int) -> None:
    release = _release(world, number)
    assert "download" in release
    assert release["download"] is None


@then(parsers.parse("роздача {number:d} на стрімі"))
def on_stream(world: World, number: int) -> None:
    assert _release(world, number).get("streaming") is True


@then(parsers.parse("картка каже, що тайтл скачується на {percent:d}%"))
def card_downloading(world: World, percent: int) -> None:
    assert world.response.json()["downloading"] == percent


@then(parsers.parse("на стіні {count:d} тайтлів"))
def wall_count(world: World, count: int) -> None:
    assert world.response.json()["total"] == count


# --- Прибирання роздачі з борди -------------------------------------------------

_MODES: dict[str, RemoveMode] = {
    "стрім": "stream",
    "файли": "files",
    "лише торент": "torrent",
}


@pytest.fixture
def strm_root(tmp_path: Path) -> Path:
    root = tmp_path / "strm"
    root.mkdir()
    return root


@pytest.fixture
def disk(tmp_path: Path) -> Path:
    root = tmp_path / "downloads"
    for folder in ("movies", "shows"):
        (root / folder).mkdir(parents=True)
    return root


@pytest.fixture
def messenger() -> FakeMessenger:
    return FakeMessenger()


@pytest.fixture
def media_server() -> FakeMediaServer:
    return FakeMediaServer()


@given(parsers.parse('у теці .strm є "{path}" роздачі "{link}"'))
def strm_file(strm_root: Path, path: str, link: str) -> None:
    target = strm_root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        f"http://tv.lan:8090/stream?link={info_hash_of(link)}&index=1&play"
    )


@when(parsers.parse('прибирають роздачу "{link}": {mode}'))
def remove_release(client: TestClient, world: World, link: str, mode: str) -> None:
    world.response = client.post(
        f"/board/releases/{info_hash_of(link)}/remove", json={"mode": _MODES[mode]}
    )


@when(parsers.parse('прибирають роздачу "{link}" способом "{mode}"'))
def remove_release_raw(client: TestClient, world: World, link: str, mode: str) -> None:
    world.response = client.post(
        f"/board/releases/{info_hash_of(link)}/remove", json={"mode": mode}
    )


def _queued(portal: BlockingPortal, engine: AsyncEngine) -> list[tuple[str, Any]]:
    async def read() -> list[tuple[str, Any]]:
        async with engine.connect() as conn:
            rows = await conn.execute(
                text("SELECT kind, payload FROM jobs WHERE state = 'queued'")
            )
            return [(row[0], row[1]) for row in rows]

    return portal.call(read)


def _removals(portal: BlockingPortal, engine: AsyncEngine) -> list[tuple[str, Any]]:
    kinds = {STREAM_REMOVE_JOB, DOWNLOAD_REMOVE_JOB}
    return [job for job in _queued(portal, engine) if job[0] in kinds]


@then(parsers.parse('у черзі задача прибирання стріму роздачі "{link}"'))
def stream_job_queued(portal: BlockingPortal, engine: AsyncEngine, link: str) -> None:
    jobs = _removals(portal, engine)
    assert [(kind, payload["h"]) for kind, payload in jobs] == [
        (STREAM_REMOVE_JOB, info_hash_of(link))
    ]


@then(parsers.parse('у черзі задача видалення скачаного роздачі "{link}"'))
def download_job_queued(portal: BlockingPortal, engine: AsyncEngine, link: str) -> None:
    jobs = _removals(portal, engine)
    assert [(kind, payload["h"]) for kind, payload in jobs] == [
        (DOWNLOAD_REMOVE_JOB, info_hash_of(link))
    ]


@then("у черзі нема задач видалення")
def no_removal_jobs(portal: BlockingPortal, engine: AsyncEngine) -> None:
    assert _removals(portal, engine) == []


def _claim(portal: BlockingPortal, queue: PostgresJobQueue, kind: str) -> Any:
    job = portal.call(queue.claim, "test")
    assert job is not None, f"задачі {kind} нема"
    assert job.kind == kind
    return job


async def _complete(queue: JobQueue, job: Any) -> None:
    await queue.complete(job.id, attempt=job.attempts)


@when("воркер прибирає стрім без повідомлення в чат")
def worker_removes_stream(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    streamer: FakeStreamer,
    messenger: FakeMessenger,
    media_server: FakeMediaServer,
    strm_root: Path,
    clock: FakeClock,
) -> None:
    job = _claim(portal, queue, STREAM_REMOVE_JOB)
    use_case = RemoveStream(
        streamer=streamer,
        library=FilesystemStrmLibrary(str(strm_root)),
        messenger=messenger,
        media_server=media_server,
        queue=queue,
        clock=clock,
    )
    portal.call(use_case.execute, job.payload)
    portal.call(_complete, queue, job)
    assert messenger.edits == []


@when("воркер видаляє скачане без повідомлення в чат")
def worker_removes_download(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    uow: UnitOfWorkFactory,
    downloads: FakeDownloads,
    messenger: FakeMessenger,
    media_server: FakeMediaServer,
    disk: Path,
    clock: FakeClock,
) -> None:
    job = _claim(portal, queue, DOWNLOAD_REMOVE_JOB)
    use_case = RemoveDownload(
        downloads=downloads,
        folder=FilesystemDownloadsFolder(str(disk)),
        messenger=messenger,
        media_server=media_server,
        queue=queue,
        clock=clock,
        viewing=uow,
    )
    portal.call(use_case.execute, job.payload)
    portal.call(_complete, queue, job)
    assert messenger.edits == []


@when(parsers.parse('у Telegram прибирають скачане "{link}" лише торент'))
def telegram_removes_torrent(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    downloads: FakeDownloads,
    messenger: FakeMessenger,
    clock: FakeClock,
    link: str,
) -> None:
    clicks = DownloadClicks(
        downloads=downloads,
        messenger=messenger,
        clock=clock,
        queue=queue,
        viewing=uow,
    )
    until = int(clock.now().timestamp()) + 600
    data = {"h": info_hash_of(link), "files": 0, "p": 1, "until": until, "v": 2}
    assert portal.call(clicks.execute, Action.REMOVE_YES, data) is True


@when(parsers.parse('у TorrServer торент "{link}" прибрали поза бордою'))
def removed_elsewhere(streamer: FakeStreamer, link: str) -> None:
    streamer.torrents.pop(info_hash_of(link))


@then(parsers.parse('у TorrServer торента "{link}" нема'))
def torrserver_lacks(streamer: FakeStreamer, link: str) -> None:
    assert info_hash_of(link) not in streamer.torrents


@then(parsers.parse('у TorrServer торент "{link}" є'))
def torrserver_still_has(streamer: FakeStreamer, link: str) -> None:
    assert info_hash_of(link) in streamer.torrents


@then(parsers.parse('файл .strm "{path}" прибрано'))
def strm_gone(strm_root: Path, path: str) -> None:
    assert not (strm_root / path).exists()


@then(parsers.parse('qBittorrent видалив "{link}" разом з файлами'))
def qbit_removed_with_files(downloads: FakeDownloads, link: str) -> None:
    assert downloads.removed == [(info_hash_of(link), True)]


@then(parsers.parse('qBittorrent видалив "{link}" без файлів'))
def qbit_removed_without_files(downloads: FakeDownloads, link: str) -> None:
    assert downloads.removed == [(info_hash_of(link), False)]


@then("qBittorrent нічого не видаляв")
def qbit_untouched(downloads: FakeDownloads) -> None:
    assert downloads.removed == []


def _wall_item(client: TestClient, title: str) -> dict[str, Any]:
    items = client.get("/board/titles").json()["items"]
    found = [item for item in items if item["title"] == title]
    assert len(found) == 1, [item["title"] for item in items]
    item: dict[str, Any] = found[0]
    return item


@then(parsers.parse('на стіні є "{title}" без значка «доступно»'))
def wall_not_available(client: TestClient, title: str) -> None:
    assert _wall_item(client, title)["available"] is False


@then(parsers.parse('на стіні є "{title}" зі значком «доступно»'))
def wall_available(client: TestClient, title: str) -> None:
    assert _wall_item(client, title)["available"] is True


@then(parsers.parse('в історії картки "{title}" {count:d} додавання'))
def card_history(client: TestClient, title: str, count: int) -> None:
    card = client.get(f"/board/titles/{_wall_item(client, title)['id']}").json()
    assert len(card["history"]) == count


@then(parsers.parse("роздача {number:d} лишила файли в Jellyfin"))
def kept_files(world: World, number: int) -> None:
    assert _release(world, number).get("kept") is True


@given(parsers.parse('у твору "{title}" id TMDB {tmdb_id:d}'))
def has_tmdb_id(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    tmdb_id: int,
) -> None:
    async def save() -> None:
        async with uow() as tx:
            work = await tx.works.get(world.works[title])
            assert work is not None
            await tx.works.update(replace(work, tmdb_id=tmdb_id))
            await tx.commit()

    portal.call(save)


@given(
    parsers.re(
        r'Jellyfin бачить роздачу "(?P<link>[^"]+)" як "(?P<item>[^"]+)", '
        r"перекодування (?P<verdict>не потрібне|потрібне: .+|не вдалося перевірити)"
    )
)
def jellyfin_sees(playback: FakePlayback, link: str, item: str, verdict: str) -> None:
    playback.seen[info_hash_of(link)] = Found(link_id=item, probe_id=item)
    if verdict == "не потрібне":
        playback.verdicts[item] = Transcoding(needed=False)
    elif verdict.startswith("потрібне"):
        codes = tuple(c.strip() for c in verdict.split(": ", 1)[1].split(","))
        playback.verdicts[item] = Transcoding(needed=True, reasons=codes)
    else:
        playback.verdicts[item] = Transcoding(needed=None)


@given("Jellyfin не відповідає")
def jellyfin_down(playback: FakePlayback) -> None:
    playback.down = True


def _play(client: TestClient, world: World, title_id: str, link: str) -> None:
    world.response = client.get(
        f"/board/titles/{title_id}/play", params={"release": info_hash_of(link)}
    )


@when(parsers.parse('просять відтворити роздачу "{link}" тайтла "{title}"'))
def play_release(client: TestClient, world: World, link: str, title: str) -> None:
    wall = client.get("/board/titles").json()["items"]
    found = [item for item in wall if item["title"] == title]
    assert len(found) == 1, [item["title"] for item in wall]
    _play(client, world, found[0]["id"], link)


@when(parsers.parse('просять відтворити роздачу "{link}" за id тайтла "{title_id}"'))
def play_by_id(client: TestClient, world: World, link: str, title_id: str) -> None:
    _play(client, world, title_id, link)


@then(parsers.parse('посилання «Інформація» "{url}"'))
def info_link_is(world: World, url: str) -> None:
    assert _card(world).get("info_url") == url


def _play_body(world: World) -> dict[str, Any]:
    assert world.response.status_code == 200, world.response.text
    body: dict[str, Any] = world.response.json()
    return body


@then(parsers.parse('відтворення готове: посилання "{url}", перекодування "{verdict}"'))
def play_ready(world: World, url: str, verdict: str) -> None:
    body = _play_body(world)
    assert (body["state"], body["url"], body["transcode"]) == ("ready", url, verdict)


@then("причин перекодування немає")
def no_reasons(world: World) -> None:
    assert _play_body(world)["reasons"] == []


@then(parsers.parse("причини перекодування: {reasons}"))
def reasons_are(world: World, reasons: str) -> None:
    expected = [part.strip().strip('"') for part in reasons.split('", "')]
    assert _play_body(world)["reasons"] == expected


@then(parsers.parse('відтворення неможливе: "{state}"'))
def play_refused(world: World, state: str) -> None:
    body = _play_body(world)
    assert (body["state"], body["url"]) == (state, None)


@then(parsers.parse('Jellyfin питали про роздачу "{link}"'))
def jellyfin_asked_release(playback: FakePlayback, link: str) -> None:
    assert [h for _, h in playback.finds] == [info_hash_of(link)]


@then(parsers.parse('Jellyfin питали про id TMDB {tmdb_id:d} і роздачу "{link}"'))
def jellyfin_asked_tmdb(playback: FakePlayback, tmdb_id: int, link: str) -> None:
    assert playback.finds == [(tmdb_id, info_hash_of(link))]


@then("Jellyfin не питали")
def jellyfin_not_asked(playback: FakePlayback) -> None:
    assert playback.finds == []
    assert playback.probed == []


_LINKS = {
    "посилання оновлюване": ("https://prowlarr.test/1/download?link=x", ""),
    "magnet": ("", "magnet"),
    "власний .torrent": ("", "own_torrent"),
}


@given(
    parsers.re(
        r'у роздачі "(?P<link>[^"]+)" сезон (?P<season>\d+): є (?P<have>\d+)'
        r"(?: з (?P<total>\d+) серій| серій, скільки всього невідомо)"
        r", (?P<kind>посилання оновлюване|magnet|власний \.torrent)"
    ),
    converters={"season": int, "have": int},
)
def release_progress(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    link: str,
    season: int,
    have: int,
    total: str | None,
    kind: str,
) -> None:
    url, block = _LINKS[kind]
    progress = SeasonProgress(
        season=season,
        have=have,
        total=None if total is None else int(total),
        update_url=url,
        block=block,
    )

    async def save() -> None:
        async with uow() as tx:
            await tx.viewing.set_progress(info_hash_of(link), progress)
            await tx.commit()

    portal.call(save)


@given(parsers.parse('стрім "{link}" замінено новішим'))
def stream_replaced(portal: BlockingPortal, engine: AsyncEngine, link: str) -> None:
    async def run() -> None:
        async with engine.begin() as conn:
            await conn.execute(
                text("UPDATE views SET replaced_at = now() WHERE info_hash = :h"),
                {"h": info_hash_of(link)},
            )

    portal.call(run)


@when(parsers.parse('вмикають стеження за роздачею "{link}"'))
def enable_watch(client: TestClient, world: World, link: str) -> None:
    world.response = client.post(f"/board/releases/{info_hash_of(link)}/watch")


@then(parsers.parse('відповідь {status:d} з кодом "{code}"'))
def status_with_code(world: World, status: int, code: str) -> None:
    assert world.response.status_code == status, world.response.text
    assert world.response.json()["code"] == code


def _watch_of(
    portal: BlockingPortal, uow: UnitOfWorkFactory, link: str
) -> list[WallSeries]:
    async def read() -> list[WallSeries]:
        async with uow() as tx:
            return list(await tx.wall.series([info_hash_of(link)]))

    return portal.call(read)


@then(parsers.parse('за роздачею "{link}" стежимо'))
def is_watched(portal: BlockingPortal, uow: UnitOfWorkFactory, link: str) -> None:
    found = _watch_of(portal, uow, link)
    assert [w.enabled for w in found] == [True], found


@then(parsers.parse('за роздачею "{link}" не стежимо'))
def is_not_watched(portal: BlockingPortal, uow: UnitOfWorkFactory, link: str) -> None:
    assert not [w for w in _watch_of(portal, uow, link) if w.enabled]


@then(parsers.parse('за роздачею "{link}" одне стеження'))
def one_watch(portal: BlockingPortal, uow: UnitOfWorkFactory, link: str) -> None:
    assert len(_watch_of(portal, uow, link)) == 1


@then(parsers.parse('стеження за роздачею "{link}" належить скачаному сезону'))
def watch_is_download(
    portal: BlockingPortal, uow: UnitOfWorkFactory, link: str
) -> None:
    found = _watch_of(portal, uow, link)
    assert [(w.downloaded, w.season, w.have, w.total) for w in found] == [
        (True, 1, 5, 10)
    ]


@then(parsers.parse('посилання для оновлення роздачі "{link}" те саме, що було'))
def same_update_link(portal: BlockingPortal, uow: UnitOfWorkFactory, link: str) -> None:
    async def read() -> list[str]:
        async with uow() as tx:
            return [
                w.torrent_url
                for w in await tx.series.all()
                if w.info_hash == info_hash_of(link)
            ]

    assert portal.call(read) == ["https://prowlarr.test/1/download?link=x"]


@then("пошуків у базі нема")
def no_searches(portal: BlockingPortal, engine: AsyncEngine) -> None:
    async def count() -> int:
        async with engine.connect() as conn:
            return int(
                (await conn.execute(text("SELECT count(*) FROM searches"))).scalar_one()
            )

    assert portal.call(count) == 0


def _series_of(world: World, number: int) -> dict[str, Any]:
    state = _release(world, number).get("series")
    assert state is not None, _release(world, number)
    assert isinstance(state, dict)
    return state


@then(parsers.parse("у роздачі {number:d} стеження можна ввімкнути"))
def can_watch(world: World, number: int) -> None:
    state = _series_of(world, number)
    assert (state.get("watching"), state.get("can_watch"), state.get("reason")) == (
        False,
        True,
        None,
    ), state


@then(parsers.parse("у роздачі {number:d} стеження вимкнено, але його можна ввімкнути"))
def can_watch_again(world: World, number: int) -> None:
    state = _series_of(world, number)
    assert (state.get("watching"), state.get("can_watch")) == (False, True), state


@then(parsers.parse("у роздачі {number:d} стеження ввімкнено"))
def is_watching(world: World, number: int) -> None:
    state = _series_of(world, number)
    assert (state.get("watching"), state.get("can_watch")) == (True, False), state


@then(
    parsers.parse(
        'у роздачі {number:d} стеження не можна ввімкнути: причина "{reason}"'
    )
)
def cannot_watch(world: World, number: int, reason: str) -> None:
    state = _series_of(world, number)
    assert (state.get("watching"), state.get("can_watch"), state.get("reason")) == (
        False,
        False,
        reason,
    ), state


@then(parsers.parse("у роздачі {number:d} є {have:d} серій, скільки всього невідомо"))
def total_unknown(world: World, number: int, have: int) -> None:
    state = _series_of(world, number)
    assert (state["have"], state["total"]) == (have, None), state


@then(
    parsers.parse(
        "у роздачі {number:d} є {have:d} з {total:d} серій сезону {season:d}, стеження нема"
    )
)
def counter_without_watch(
    world: World, number: int, have: int, total: int, season: int
) -> None:
    state = _series_of(world, number)
    assert (state["season"], state["have"], state["total"], state.get("watching")) == (
        season,
        have,
        total,
        False,
    ), state


@then(parsers.parse("у роздачі {number:d} перевірки призупинено"))
def checks_paused(world: World, number: int) -> None:
    assert _series_of(world, number).get("paused") is True


@then(parsers.parse("у роздачі {number:d} перевірки не призупинено"))
def checks_not_paused(world: World, number: int) -> None:
    assert _series_of(world, number).get("paused") is False


@then("роздачі в записах історії по порядку:")
def history_releases(world: World, datatable: list[list[str]]) -> None:
    def cell(value: Any) -> str:
        if value is None:
            return "—"
        return ", ".join(value) if isinstance(value, list) else str(value)

    fields = ("name", "quality", "size", "tracker", "seeders", "audio_languages")
    found = [
        [cell((item.get("release") or {}).get(name)) for name in fields]
        for item in _card(world)["history"]
    ]
    assert found == datatable[1:]


@then("у записі історії роздачі нема")
def history_without_release(world: World) -> None:
    (item,) = _card(world)["history"]
    assert "release" in item, item
    assert item["release"] is None
