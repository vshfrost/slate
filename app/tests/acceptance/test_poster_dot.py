"""Кроки для features/poster_dot*.feature: крапка «нове» на постері в Jellyfin."""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text

from application.board.wall import BuildWall
from application.dots.sync import SyncPosterDots
from application.ports.library import MediaServerUnavailable
from application.ports.playback import Found
from application.ports.played import Played
from application.ports.series import SeriesWatch
from application.ports.viewing import View
from application.ports.waitlist import WaitEntry
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.works.work import Work
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.media.poster_dot import PillowPosterDot
from tests.support import png
from tests.support.clock import FakeClock
from tests.support.playback import FakePlayback
from tests.support.poster_images import FakePosterImages
from tests.support.torrents import FakeDownloads, FakeStreamer, info_hash_of

scenarios(
    "features/poster_dot.feature",
    "features/poster_dot_foreign.feature",
    "features/poster_dot_failures.feature",
    "features/poster_dot_episodes.feature",
    "features/poster_dot_episodes_clear.feature",
    "features/poster_dot_episodes_guard.feature",
)

_USER = UserId(UUID(int=1))
_SHOW = "Dune Prophecy (2024)"
_MARK = b"|dot"
_FILL = (197, 154, 255)  # #c59aff
_GREY = (128, 128, 128)


class FakeDot:
    """Крапка для сценаріїв, яким не потрібні пікселі: дописує мітку в кінець."""

    def apply(self, image: bytes, content_type: str) -> tuple[bytes, str]:
        return image + _MARK, content_type


class DroppingImages(FakePosterImages):
    """Jellyfin, що записує постер, але обриває зв'язок до відповіді."""

    drop_next = False

    async def write(
        self, item_id: str, data: bytes, content_type: str, image: str = "Primary"
    ) -> str:
        tag = await super().write(item_id, data, content_type, image)
        if self.drop_next:
            self.drop_next = False
            raise MediaServerUnavailable("Jellyfin не відповідає")
        return tag


@dataclass
class World:
    works: dict[str, UUID] = field(default_factory=dict)
    counter: int = 0
    real_dot: bool = False
    failure: Exception | None = None

    def next_id(self) -> UUID:
        self.counter += 1
        return UUID(int=0xD000 + self.counter)


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def uow(engine: Any) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def images() -> DroppingImages:
    return DroppingImages()


@pytest.fixture
def playback() -> FakePlayback:
    return FakePlayback()


@pytest.fixture
def streamer(clock: FakeClock) -> FakeStreamer:
    return FakeStreamer(clock)


@pytest.fixture
def downloads() -> FakeDownloads:
    return FakeDownloads()


def _at(stamp: str) -> datetime:
    return datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)


def _poster(name: str) -> bytes:
    return b"poster:" + name.encode() + b"\x00\xff\xfe"


def _work(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str, kind: str
) -> UUID:
    if title in world.works:
        return world.works[title]
    work_id = world.next_id()

    async def add() -> None:
        async with uow() as tx:
            await tx.works.add(
                Work(id=work_id, kind=kind, title=title, other_title="", year=2021)  # type: ignore[arg-type]
            )
            await tx.commit()

    portal.call(add)
    world.works[title] = work_id
    return work_id


def _view(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    *,
    link: str,
    title: str,
    at: str,
    kind: str,
    channel: Channel,
) -> None:
    work_id = _work(portal, uow, world, title, kind)

    async def add() -> None:
        async with uow() as tx:
            await tx.viewing.add_view(
                View(
                    id=world.next_id(),
                    user_id=_USER,
                    title=title,
                    quality="1080p",
                    tracker="Toloka",
                    info_hash=info_hash_of(link),
                    watched_at=_at(at),
                    series=kind == "tv",
                    work_id=work_id,
                    channel=channel,
                )
            )
            await tx.commit()

    portal.call(add)


def _tick(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    clock: FakeClock,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    playback: FakePlayback,
    images: DroppingImages,
) -> None:
    sync = SyncPosterDots(
        uow=uow,
        wall=BuildWall(uow=uow, streamer=streamer, downloads=downloads),
        playback=playback,
        images=images,
        drawer=PillowPosterDot() if world.real_dot else FakeDot(),
        clock=clock,
    )
    clock.advance(timedelta(minutes=1))
    world.failure = None
    try:
        portal.call(sync.execute, {})
    except Exception as error:
        world.failure = error


@pytest.fixture
def tick(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    clock: FakeClock,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    playback: FakePlayback,
    images: DroppingImages,
) -> Any:
    def run() -> None:
        _tick(portal, uow, world, clock, streamer, downloads, playback, images)
        if world.failure is not None:
            raise world.failure

    return run


@given("крапки вже ввімкнено")
def dots_on(tick: Any, world: World) -> None:
    tick()


@given(parsers.parse('роздача "{link}" додана як "{title}" "{at}" з Telegram'))
@when(parsers.parse('роздача "{link}" додана як "{title}" "{at}" з Telegram'))
def movie_from_telegram(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    title: str,
    at: str,
) -> None:
    _view(
        portal,
        uow,
        world,
        link=link,
        title=title,
        at=at,
        kind="movie",
        channel=Channel.TELEGRAM,
    )


@given(parsers.parse('роздача "{link}" додана як "{title}" "{at}" з борди'))
@when(parsers.parse('роздача "{link}" додана як "{title}" "{at}" з борди'))
def movie_from_board(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    title: str,
    at: str,
) -> None:
    _view(
        portal,
        uow,
        world,
        link=link,
        title=title,
        at=at,
        kind="movie",
        channel=Channel.BOARD,
    )


@given(parsers.parse('роздача "{link}" додана як серіал "{title}" "{at}" з Telegram'))
def series_from_telegram(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    title: str,
    at: str,
) -> None:
    _view(
        portal,
        uow,
        world,
        link=link,
        title=title,
        at=at,
        kind="tv",
        channel=Channel.TELEGRAM,
    )


@given(parsers.parse('твір "{title}" додано з листа очікування'))
def from_waitlist(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str
) -> None:
    async def mark() -> None:
        async with uow() as tx:
            await tx.waitlist.mark_added(
                WaitEntry(
                    id=world.next_id(),
                    kind="movie",
                    tmdb_id=777,
                    ua=title,
                    en=title,
                    year=2021,
                    season=None,
                    added_at=_at("2026-01-01 10:00"),
                )
            )
            await tx.session.execute(
                text("UPDATE works SET tmdb_id = 777 WHERE id = :id"),
                {"id": world.works[title]},
            )
            await tx.commit()

    portal.call(mark)


@given(parsers.parse('роздача "{link}" замінена новішою'))
@when(parsers.parse('роздача "{link}" замінена новішою'))
def replaced(portal: BlockingPortal, uow: UnitOfWorkFactory, link: str) -> None:
    async def mark() -> None:
        async with uow() as tx:
            await tx.session.execute(
                text("UPDATE views SET replaced_at = now() WHERE info_hash = :hash"),
                {"hash": info_hash_of(link)},
            )
            await tx.commit()

    portal.call(mark)


@given(parsers.parse('Jellyfin бачить роздачу "{link}" як предмет "{item}"'))
@when(parsers.parse('Jellyfin бачить роздачу "{link}" як предмет "{item}"'))
def jellyfin_sees(playback: FakePlayback, link: str, item: str) -> None:
    playback.seen[info_hash_of(link)] = Found(item, item)


@given(parsers.parse('Jellyfin бачить роздачу "{link}" як серіал "{item}"'))
@when(parsers.parse('Jellyfin бачить роздачу "{link}" як серіал "{item}"'))
def jellyfin_sees_series(playback: FakePlayback, link: str, item: str) -> None:
    playback.seen[info_hash_of(link)] = Found(item, "ep-" + item)


@given(parsers.parse('у предмета "{item}" постер "{name}"'))
@when(parsers.parse('у предмета "{item}" постер "{name}"'))
@when(parsers.parse('у предмета "{item}" з\'являється постер "{name}"'))
def has_poster(images: DroppingImages, item: str, name: str) -> None:
    images.put(item, _poster(name))


@given(parsers.parse('у предмета "{item}" нема постера'))
def no_poster(images: DroppingImages, item: str) -> None:
    images.put(item, None)


@given(parsers.parse('у предмета "{item}" постер — сірий PNG {width:d} на {height:d}'))
def grey_png(images: DroppingImages, item: str, width: int, height: int) -> None:
    images.put(item, png.solid(width, height, _GREY))


@given("крапку малює справжній малювальник")
def real_drawer(world: World) -> None:
    world.real_dot = True


@given("після запису Jellyfin обриває зв'язок")
def drop_after_write(images: DroppingImages) -> None:
    images.drop_next = True


@given("Jellyfin не відповідає")
def jellyfin_down(images: DroppingImages) -> None:
    images.down = True


@when("Jellyfin знову відповідає")
def jellyfin_up(images: DroppingImages) -> None:
    images.down = False


@given("пошук предмета в Jellyfin не відповідає")
def search_down(playback: FakePlayback) -> None:
    playback.down = True


@when("пошук предмета в Jellyfin знову відповідає")
def search_up(playback: FakePlayback) -> None:
    playback.down = False


@given("slate звіряє крапки")
@when("slate звіряє крапки")
def sync(tick: Any) -> None:
    tick()


@when(parsers.parse('картку роздачі "{link}" відкрито на борді'))
@given(parsers.parse('картку роздачі "{link}" відкрито на борді'))
def card_opened(portal: BlockingPortal, uow: UnitOfWorkFactory, link: str) -> None:
    async def open_card() -> None:
        async with uow() as tx:
            await tx.wall.open([info_hash_of(link)])
            await tx.commit()

    portal.call(open_card)


@when(parsers.parse('у Jellyfin починають відтворювати предмет "{item}"'))
def start_playing(images: DroppingImages, item: str) -> None:
    images.now_playing = {item}


@when(parsers.parse('у Jellyfin починають відтворювати серію серіалу "{item}"'))
def start_playing_episode(images: DroppingImages, item: str) -> None:
    images.now_playing = {item, "ep-" + item}


@when(parsers.parse('у Jellyfin людина міняє постер предмета "{item}" на "{name}"'))
def person_changes(images: DroppingImages, item: str, name: str) -> None:
    images.put(item, _poster(name))


@when(parsers.parse('у Jellyfin людина стирає постер предмета "{item}"'))
def person_erases(images: DroppingImages, item: str) -> None:
    images.put(item, None)


@when(parsers.parse('тайтл роздачі "{link}" прибрано'))
def removed(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    playback: FakePlayback,
    images: DroppingImages,
    link: str,
) -> None:
    replaced(portal, uow, link)
    found = playback.seen.pop(info_hash_of(link))
    images.posters.pop(found.link_id)


@then("задача крапок завершилась без помилки")
def no_failure(world: World) -> None:
    assert world.failure is None


@then(parsers.parse('постер предмета "{item}" — "{name}" з крапкою'))
def dotted(images: DroppingImages, item: str, name: str) -> None:
    stored = images.posters[item]
    assert stored is not None
    assert stored[0] == _poster(name) + _MARK


@then(parsers.parse('постер предмета "{item}" — оригінал "{name}"'))
def original(images: DroppingImages, item: str, name: str) -> None:
    stored = images.posters[item]
    assert stored is not None
    assert stored[0] == _poster(name)


@then(parsers.parse('slate записав у предмет "{item}" лише раз'))
def written_once(images: DroppingImages, item: str) -> None:
    assert [i for i, _ in images.writes].count(item) == 1


def _stored(portal: BlockingPortal, uow: UnitOfWorkFactory) -> set[str]:
    async def read() -> set[str]:
        async with uow() as tx:
            return {record.item_id for record in await tx.dots.all()}

    return portal.call(read)


@then(parsers.parse('slate зберігає оригінал предмета "{item}"'))
def keeps_original(portal: BlockingPortal, uow: UnitOfWorkFactory, item: str) -> None:
    assert item in _stored(portal, uow)


@then(parsers.parse('slate не зберігає оригіналу предмета "{item}"'))
def keeps_none(portal: BlockingPortal, uow: UnitOfWorkFactory, item: str) -> None:
    assert item not in _stored(portal, uow)


@then(parsers.parse('на борді роздачу "{link}" вже відкрито'))
def opened_on_board(portal: BlockingPortal, uow: UnitOfWorkFactory, link: str) -> None:
    async def read() -> list[bool]:
        async with uow() as tx:
            return [
                a.opened
                for a in await tx.wall.additions()
                if a.info_hash == info_hash_of(link)
            ]

    assert portal.call(read) == [True]


@then(parsers.parse('стіна показує "{title}" ще не відкритою'))
def wall_unopened(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    title: str,
) -> None:
    wall = BuildWall(uow=uow, streamer=streamer, downloads=downloads)
    page = portal.call(lambda: wall.execute(offset=0, limit=10))
    assert [(i.title, i.unopened) for i in page.items] == [(title, True)]


def _pixels(images: FakePosterImages, item: str) -> png.Pixels:
    stored = images.posters[item]
    assert stored is not None
    return png.read(stored[0])


def _near(pixel: tuple[int, int, int], want: tuple[int, int, int], by: int = 6) -> bool:
    return all(abs(a - b) <= by for a, b in zip(pixel, want, strict=True))


@then(
    parsers.parse(
        'центр крапки на постері "{item}" — 10% від лівого краю й 10,6% ширини від нижнього, колір #c59aff'
    )
)
def dot_center(images: DroppingImages, item: str) -> None:
    pixels = _pixels(images, item)
    x = round(0.10 * pixels.width)
    y = round(pixels.height - 0.106 * pixels.width)
    assert _near(pixels.at(x, y), _FILL)
    assert pixels.at(pixels.width - 10, 10) == _GREY  # решта постера не змінена


@then(parsers.parse('діаметр крапки на постері "{item}" — 3,7% ширини'))
def dot_diameter(images: DroppingImages, item: str) -> None:
    pixels = _pixels(images, item)
    y = round(pixels.height - 0.106 * pixels.width)
    center, half = 0.10 * pixels.width, (0.037 / 2 + 0.003) * pixels.width
    # Частка «заливки» в пікселі за зеленим каналом: обвід поруч темний (≈50), заливка — 154.
    filled = sum(
        min(max((pixels.at(x, y)[1] - 50) / (154 - 50), 0), 1)
        for x in range(int(center - half), int(center + half) + 1)
    )
    assert abs(filled - 0.037 * pixels.width) <= 1.5


@then("навколо крапки темний обвід, а далеко від неї постер не змінено")
def dot_outline(images: DroppingImages) -> None:
    pixels = _pixels(images, "m1")
    x = 0.10 * pixels.width
    y = round(pixels.height - 0.106 * pixels.width)
    ring = round(x + 0.0185 * pixels.width + 0.003 * pixels.width)
    assert pixels.at(ring, y)[0] < 90  # темніший за постер (128) і за заливку (197)
    for far in (
        (round(x), round(pixels.height * 0.5)),
        (round(x + 0.15 * pixels.width), y),
        (round(x), y - round(0.15 * pixels.width)),
    ):
        assert pixels.at(*far) == _GREY


# --- Крапка для нових серій ---


def _episode_path(code: str) -> str:
    return f"{_SHOW}/Season 01/{code}.strm"


def _codes(listed: str) -> list[str]:
    return [code.strip() for code in listed.split(",") if code.strip()]


@given(parsers.parse('роздача "{link}" додана як серіал "{title}" "{at}" з борди'))
def series_from_board(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    title: str,
    at: str,
) -> None:
    _view(
        portal,
        uow,
        world,
        link=link,
        title=title,
        at=at,
        kind="tv",
        channel=Channel.BOARD,
    )


def _watch(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    fresh: list[str],
) -> None:
    async def save() -> None:
        async with uow() as tx:
            watch = SeriesWatch(
                id=world.next_id(),
                info_hash=info_hash_of(link),
                release_title="Dune Prophecy S01",
                torrent_url="",
                name=_SHOW,
                year=2024,
                season=1,
                have=4,
                total=6,
                added_at=_at("2026-01-01 10:00"),
                changed_at=_at("2026-01-01 10:00"),
                fresh=tuple(_episode_path(code) for code in fresh),
            )
            await tx.series.add(watch)
            await tx.commit()

    portal.call(save)


@given(parsers.parse('за роздачею "{link}" стежимо сезон 1, нові серії "{codes}"'))
@given(parsers.parse('за роздачею "{link}" стежимо сезон 1, нова серія "{codes}"'))
def watching_with_new(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    codes: str,
) -> None:
    _watch(portal, uow, world, link, _codes(codes))


@given(parsers.parse('за роздачею "{link}" стежимо сезон 1, нових серій нема'))
def watching_without_new(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, link: str
) -> None:
    _watch(portal, uow, world, link, [])


def _set_fresh(
    portal: BlockingPortal, uow: UnitOfWorkFactory, link: str, fresh: list[str]
) -> None:
    async def change() -> None:
        async with uow() as tx:
            (watch,) = [
                w for w in await tx.series.all() if w.info_hash == info_hash_of(link)
            ]
            await tx.series.update(
                replace(watch, fresh=tuple(_episode_path(c) for c in fresh))
            )
            await tx.commit()

    portal.call(change)


@when(parsers.parse('перевірка серіалу "{link}" прибрала нові серії'))
def check_cleared(portal: BlockingPortal, uow: UnitOfWorkFactory, link: str) -> None:
    _set_fresh(portal, uow, link, [])


def _switch_release(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    new: str,
    fresh: list[str],
) -> None:
    replaced(portal, uow, link)
    _view(
        portal,
        uow,
        world,
        link=new,
        title="Дюна: Пророцтво",
        at="2026-01-02 10:00",
        kind="tv",
        channel=Channel.BOARD,
    )

    async def move() -> None:
        async with uow() as tx:
            (watch,) = [
                w for w in await tx.series.all() if w.info_hash == info_hash_of(link)
            ]
            await tx.series.update(
                replace(
                    watch,
                    info_hash=info_hash_of(new),
                    fresh=tuple(_episode_path(c) for c in fresh),
                )
            )
            await tx.commit()

    portal.call(move)


@when(parsers.parse('роздачу "{link}" оновлено новою "{new}" без нових серій'))
def switched_without_new(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, link: str, new: str
) -> None:
    _switch_release(portal, uow, world, link, new, [])


@when(
    parsers.parse('роздачу "{link}" оновлено новою "{new}" з новими серіями "{codes}"')
)
def switched_with_new(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    link: str,
    new: str,
    codes: str,
) -> None:
    _switch_release(portal, uow, world, link, new, _codes(codes))


@given(parsers.parse('серіал "{title}" переглянуто повністю'))
def fully_watched(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, title: str
) -> None:
    async def record() -> None:
        async with uow() as tx:
            await tx.played.add(
                Played(
                    id=world.next_id(),
                    key=f"season:{title}:1",
                    kind="season",
                    title=title,
                    year=2024,
                    season=1,
                    last_episode=6,
                    played_at=_at("2026-01-01 12:00"),
                    work_id=world.works[title],
                )
            )
            await tx.commit()

    portal.call(record)


@given(parsers.parse('у серіалу "{show}" є серії "{codes}" з картинками'))
@when(parsers.parse('у серіалу "{show}" є серії "{codes}" з картинками'))
def show_episodes(images: DroppingImages, show: str, codes: str) -> None:
    images.episodes[show] = {}
    for code in _codes(codes):
        images.episodes[show][_episode_path(code)] = f"{show}-{code}"
        images.put(f"{show}-{code}", _poster(code.lower()))


@given(parsers.parse('у предмета "{item}" горизонтальна картинка "{name}"'))
@given(parsers.parse('у серіалу "{item}" горизонтальна картинка "{name}"'))
@when(parsers.parse('у серіалу "{item}" з\'являється горизонтальна картинка "{name}"'))
def has_wide(images: DroppingImages, item: str, name: str) -> None:
    images.put(item, _poster(name), image="Thumb")


@given(parsers.parse('у серіалу "{item}" нема горизонтальної картинки'))
def no_wide(images: DroppingImages, item: str) -> None:
    images.put(item, None, image="Thumb")


@given(parsers.parse('у серії "{code}" серіалу "{show}" нема картинки'))
def no_episode_picture(images: DroppingImages, code: str, show: str) -> None:
    images.put(f"{show}-{code}", None)


@when(parsers.parse('у серії "{code}" серіалу "{show}" з\'являється картинка "{name}"'))
def episode_picture_appears(
    images: DroppingImages, code: str, show: str, name: str
) -> None:
    images.put(f"{show}-{code}", _poster(name))


@when(
    parsers.parse('у Jellyfin починають відтворювати серію "{code}" серіалу "{show}"')
)
def start_playing_code(images: DroppingImages, code: str, show: str) -> None:
    images.now_playing = {show, f"{show}-{code}"}


@then(parsers.parse('горизонтальна картинка предмета "{item}" — "{name}" з крапкою'))
def wide_dotted(images: DroppingImages, item: str, name: str) -> None:
    stored = images.posters[images.key(item, "Thumb")]
    assert stored is not None
    assert stored[0] == _poster(name) + _MARK


@then(parsers.parse('горизонтальна картинка предмета "{item}" — оригінал "{name}"'))
def wide_original(images: DroppingImages, item: str, name: str) -> None:
    stored = images.posters[images.key(item, "Thumb")]
    assert stored is not None
    assert stored[0] == _poster(name)


@then(parsers.parse('картинка серії "{code}" серіалу "{show}" — "{name}" з крапкою'))
def episode_dotted(images: DroppingImages, code: str, show: str, name: str) -> None:
    dotted(images, f"{show}-{code}", name)


@then(parsers.parse('картинка серії "{code}" серіалу "{show}" — оригінал "{name}"'))
def episode_original(images: DroppingImages, code: str, show: str, name: str) -> None:
    original(images, f"{show}-{code}", name)


@then(
    parsers.parse('slate записав у горизонтальну картинку предмета "{item}" лише раз')
)
def wide_written_once(images: DroppingImages, item: str) -> None:
    assert [i for i, _ in images.writes].count(images.key(item, "Thumb")) == 1


def _new_episodes(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    title: str,
) -> bool:
    wall = BuildWall(uow=uow, streamer=streamer, downloads=downloads)
    page = portal.call(lambda: wall.execute(offset=0, limit=10))
    (state,) = [i.new_episodes for i in page.items if i.title == title]
    return state


@then(parsers.parse('на борді "{title}" є нові серії'))
def board_has_new(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    title: str,
) -> None:
    assert _new_episodes(portal, uow, streamer, downloads, title)


@then(parsers.parse('на борді "{title}" нових серій нема'))
def board_has_no_new(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    title: str,
) -> None:
    assert not _new_episodes(portal, uow, streamer, downloads, title)
