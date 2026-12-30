"""Кроки для features/telegram_card.feature: картка пошуку (rich-повідомлення) проти фейкового Bot API."""

import io
import re
import urllib.request
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, cast

import pytest
from anyio.from_thread import BlockingPortal
from PIL import Image
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.ports.messenger import (
    BlockKind,
    Button,
    CardBlock,
    MessageEdit,
    OutgoingMessage,
    SentMessage,
)
from domain.identity.access import Action
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.telegram.messenger import TelegramMessenger
from tests.support.bot_api import FakeBotApi, refusal
from tests.support.clock import FakeClock

scenarios("features/telegram_card.feature")

TOKEN = "123456:bot-token-for-bdd"  # noqa: S105 — тестовий, не секрет
CHAT = "-1001234567890"
POSTER = "https://image.example/poster.jpg"
TITLE = "🔎 Чорний кролик (2025)"
POSTER_MEDIA = [
    {"id": "poster", "media": {"type": "photo", "media": "attach://poster"}}
]


def _stream(n: int) -> Button:
    return Button("4K · ▶️ стрім", Action.STREAM, {"search": "s1", "n": n}, primary=True)


def _row(*buttons: Button) -> CardBlock:
    return CardBlock(BlockKind.BUTTONS, buttons=buttons)


def _heading(text: str) -> CardBlock:
    return CardBlock(BlockKind.HEADING, text)


_WAIT = Button("⏳ Чекати", Action.WAIT, {"search": "s1"})
CARD = (
    _heading("Українською"),
    _row(
        _stream(1), Button("4K DV · ⬇️ 66 ГБ", Action.DOWNLOAD, {"search": "s1", "n": 2})
    ),
    _heading("Російською"),
    _row(_stream(3)),
    CardBlock(
        BlockKind.TEXT, "Є 4K Dolby Vision, 66,3 ГБ — бракує місця: лишилося 20 ГБ"
    ),
    _heading("Або"),
    _row(_WAIT),
)
NEWER = (_heading("Українською"), _row(_stream(1)), _heading("Або"), _row(_WAIT))
NUMBERED = (
    (Button("1", Action.STREAM, {"search": "s1", "n": 1}),),
    (_WAIT,),
)


LONG = "Дуже довга назва фільму, яка не вміщається в одну кнопку Telegram навіть у два рядки"


def _pick(tmdb_id: int, text: str, *, cell: bool) -> Button:
    args: dict[str, str | int] = {"pick": "p1", "user": "2001", "at": 0, "q": "q"}
    args |= {"id": tmdb_id, "kind": "movie"}
    return Button(text, Action.TITLE, args, link=cell)


def _list(names: tuple[str, ...], query: str) -> OutgoingMessage:
    cells = tuple(_pick(11 + n, f"🎞 {name}", cell=True) for n, name in enumerate(names))
    return OutgoingMessage(
        title="🔎 Що саме шукаємо?",
        text="Знайшов у каталозі",
        buttons=tuple((_pick(11, name, cell=False),) for name in names),
        card=(
            CardBlock(BlockKind.TEXT, f"Знайшов у каталозі за «{query}»:"),
            CardBlock(BlockKind.TABLE, buttons=cells),
        ),
    )


@dataclass
class World:
    api: FakeBotApi
    uow: UnitOfWorkFactory
    messenger: TelegramMessenger
    sent: SentMessage | None = None
    error: Exception | None = None
    sent_calls: int = 0

    def calls(self) -> list[str]:
        return [method for method, _ in self.api.calls]

    def after_send(self) -> list[tuple[str, dict[str, Any]]]:
        assert self.error is None, repr(self.error)
        return self.api.calls[self.sent_calls :]


@pytest.fixture
def world(
    monkeypatch: pytest.MonkeyPatch, engine: AsyncEngine, clock: FakeClock
) -> World:
    api = FakeBotApi(TOKEN)
    monkeypatch.setattr(urllib.request, "urlopen", api.urlopen)
    uow = unit_of_work_factory(engine)

    async def sleep(seconds: float) -> None:
        return None

    pause: Callable[[float], Awaitable[None]] = sleep
    messenger = TelegramMessenger(
        token=TOKEN, chat_id=CHAT, unit_of_work=uow, clock=clock, sleep=pause
    )
    return World(api=api, uow=uow, messenger=messenger)


def _send(world: World, portal: BlockingPortal, message: OutgoingMessage) -> None:
    try:
        world.sent = portal.call(world.messenger.send, message)
    except Exception as error:  # крок «Тоді» перевіряє, що саме сталося
        world.error = error
    world.sent_calls = len(world.api.calls)


def _card(image: str | None) -> OutgoingMessage:
    return OutgoingMessage(
        title=TITLE,
        text="Українською\n1. 4K · ▶️ стрім",
        buttons=NUMBERED,
        image=image,
        card=CARD,
    )


def _normal(html: str) -> str:
    return re.sub(r'data="[^"]*"', 'data="…"', html)


def _rich(world: World, method: str = "sendRichMessage", *, nth: int = 0) -> Any:
    assert world.error is None, repr(world.error)
    bodies = world.api.bodies(method)
    assert len(bodies) > nth, world.calls()
    return bodies[nth]


def _keys(html: str) -> list[str]:
    return re.findall(r'data="([^"]*)"', html)


def _data(world: World, portal: BlockingPortal, key: str) -> object:
    async def read() -> object:
        async with world.uow() as tx:
            return await tx.chat_messages.button_data(key)

    return portal.call(read)


def _poster_png() -> bytes:
    """Вертикальний постер 400×600: верхня половина червона, нижня зелена."""
    image = Image.new("RGB", (400, 600), (0, 255, 0))
    image.paste((255, 0, 0), (0, 0, 400, 300))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


# --- надсилання


@given("постер за адресою доступний")
def poster_available(world: World) -> None:
    world.api.files[POSTER] = _poster_png()


@given(parsers.parse('Telegram відмовляє в "{method}" кодом {status:d}'))
def method_refused(world: World, method: str, status: int) -> None:
    world.api.answer(method, refusal(status, "Bad Request: wrong file"))


@when("надсилаємо картку з постером")
@given("надіслана картка з постером")
def send_with_poster(world: World, portal: BlockingPortal) -> None:
    _send(world, portal, _card(POSTER))


@when("надсилаємо картку без постера")
def send_without_poster(world: World, portal: BlockingPortal) -> None:
    _send(world, portal, _card(None))


@when("надсилаємо список тайтлів")
def send_list(world: World, portal: BlockingPortal) -> None:
    names = ("Black Rabbit, фільм", "Тор <3> & Локі, 2011, фільм")
    _send(world, portal, _list(names, "a<b>&c"))


@when("надсилаємо список з довгою назвою")
def send_long_list(world: World, portal: BlockingPortal) -> None:
    _send(world, portal, _list((f"{LONG}, 2021, фільм",), "Довга"))


@given("надіслано старий список тайтлів кнопками")
def send_old_list(world: World, portal: BlockingPortal) -> None:
    old = OutgoingMessage(
        title="🔎 Що саме шукаємо?",
        text="Знайшов у каталозі:\n\n1. Black Rabbit, фільм",
        buttons=((_pick(11, "Black Rabbit, фільм", cell=False),),),
    )
    _send(world, portal, old)
    assert world.calls() == ["sendMessage"]


@given("надіслане старе повідомлення з номерами")
def send_old(world: World, portal: BlockingPortal) -> None:
    old = OutgoingMessage(
        title=TITLE, text="Українською\n1. 1080p · ▶️ стрім", buttons=NUMBERED
    )
    _send(world, portal, old)
    assert world.calls() == ["sendMessage"]


@then(parsers.parse('викликано лише "{methods}"'))
def only_methods(world: World, methods: str) -> None:
    assert world.error is None, repr(world.error)
    assert world.calls() == methods.split(", ")


@then(parsers.parse("картка йде в групу бота з постером і HTML:"))
def card_with_poster(world: World, docstring: str) -> None:
    body = _rich(world)
    assert body["chat_id"] == CHAT
    rich = body["rich_message"]
    assert _normal(rich["html"]) == docstring
    assert rich["media"] == POSTER_MEDIA
    assert "poster" in body["__files__"]
    assert "slate · info" not in rich["html"]


@then("картка йде в групу бота без постера з HTML:")
def card_without_poster_html(world: World, docstring: str) -> None:
    body = _rich(world)
    assert body["chat_id"] == CHAT
    assert "media" not in body["rich_message"]
    assert _normal(body["rich_message"]["html"]) == docstring


@then(parsers.parse('в запиті нема "{word}"'))
def request_lacks(world: World, word: str) -> None:
    assert word not in _rich(world)


@when("надсилаємо таблицю з описом клітинки")
def send_note_table(world: World, portal: BlockingPortal) -> None:
    cell = Button(
        "▶️ Тор <3>, 2011",
        Action.TITLE,
        {"id": 1},
        link=True,
        note="Стрім · 4K · UA",
    )
    message = OutgoingMessage(
        title="🍿 Що є",
        text="",
        card=(CardBlock(BlockKind.TABLE, buttons=(cell,)),),
    )
    _send(world, portal, message)


@then("в HTML картки є повна довга назва в клітинці")
def long_name_whole(world: World) -> None:
    html = _rich(world)["rich_message"]["html"]
    assert f"🎞 {LONG}, 2021, фільм</tg-button></td>" in html


@then("в картці є таблиця на два рядки")
def card_has_table(world: World) -> None:
    html = _rich(world)["rich_message"]["html"]
    assert html.count("<tr>") == 2
    assert "<tg-button-row>" not in html


@then(
    parsers.parse(
        'за ключем старої кнопки списку slate віддає дію "{action}" з даними тайтла {tmdb_id:d}'
    )
)
def old_list_button(
    world: World, portal: BlockingPortal, action: str, tmdb_id: int
) -> None:
    body = world.api.bodies("sendMessage")[0]
    key = body["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    data = _data(world, portal, key)
    assert data == {"action": action, **_pick(tmdb_id, "", cell=False).args}


@then("картка йде без постера")
def card_without_poster(world: World) -> None:
    body = _rich(world)
    assert "media" not in body["rich_message"]
    assert "<img" not in body["rich_message"]["html"]
    assert "__files__" not in body
    assert "<h3>" in body["rich_message"]["html"]


@then("друга картка йде без постера")
def second_without_poster(world: World) -> None:
    first, second = world.api.bodies("sendRichMessage")
    assert "poster" in first["__files__"]
    assert "media" not in second["rich_message"]
    assert "__files__" not in second


@then(parsers.parse('в картці нема "{word}"'))
def card_lacks(world: World, word: str) -> None:
    assert word not in _rich(world)["rich_message"]["html"]


# --- постер


Pixel = tuple[int, int, int]


def _frame(world: World) -> Image.Image:
    data = _rich(world)["__files__"]["poster"]
    return Image.open(io.BytesIO(data)).convert("RGB")


def _pixel(frame: Image.Image, x: int, y: int) -> Pixel:
    return cast(Pixel, frame.getpixel((x, y)))


@then("постер у картці має розмір 1280×720")
def frame_size(world: World) -> None:
    assert _frame(world).size == (1280, 720)


@then("посередині постер цілий: угорі червоний, унизу зелений")
def poster_in_the_middle(world: World) -> None:
    frame = _frame(world)
    top, bottom = _pixel(frame, 640, 2), _pixel(frame, 640, 717)
    assert (top[0] > 200, top[1] < 60) == (True, True), top
    assert (bottom[1] > 200, bottom[0] < 60) == (True, True), bottom


@then("по боках його розмита копія: угорі червонувато, унизу зеленувато")
def blurred_sides(world: World) -> None:
    frame = _frame(world)
    for x in (40, 1240):
        top, bottom = _pixel(frame, x, 100), _pixel(frame, x, 620)
        assert (top[0] > 150, top[1] < 100) == (True, True), (x, top)
        assert (bottom[1] > 150, bottom[0] < 100) == (True, True), (x, bottom)


# --- кнопки


def _key_of(world: World, which: int) -> str:
    return _keys(_rich(world)["rich_message"]["html"])[which]


def _expect(
    world: World,
    portal: BlockingPortal,
    key: str,
    action: str,
    search: str,
    number: int | None,
) -> None:
    expected: dict[str, object] = {"action": action, "search": search}
    if number is not None:
        expected["n"] = number
    assert _data(world, portal, key) == expected


@then(
    parsers.parse(
        'за ключем першої кнопки slate віддає дію "{action}" з даними пошуку "{search}" і номером {number:d}'
    )
)
def first_button(
    world: World, portal: BlockingPortal, action: str, search: str, number: int
) -> None:
    _expect(world, portal, _key_of(world, 0), action, search, number)


@then(
    parsers.parse(
        'за ключем другої кнопки slate віддає дію "{action}" з даними пошуку "{search}" і номером {number:d}'
    )
)
def second_button(
    world: World, portal: BlockingPortal, action: str, search: str, number: int
) -> None:
    _expect(world, portal, _key_of(world, 1), action, search, number)


@then(
    parsers.parse(
        'за ключем останньої кнопки slate віддає дію "{action}" з даними пошуку "{search}" без номера'
    )
)
def last_button(world: World, portal: BlockingPortal, action: str, search: str) -> None:
    key = _keys(_rich(world)["rich_message"]["html"])[-1]
    _expect(world, portal, key, action, search, None)


@then(
    parsers.parse(
        'за ключем старої кнопки slate віддає дію "{action}" з даними пошуку "{search}" і номером {number:d}'
    )
)
def old_button(
    world: World, portal: BlockingPortal, action: str, search: str, number: int
) -> None:
    body = world.api.bodies("sendMessage")[0]
    key = body["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    _expect(world, portal, key, action, search, number)


# --- правки


@when("картку міняють на новий результат")
def edit_card(world: World, portal: BlockingPortal) -> None:
    assert world.sent is not None, repr(world.error)
    change = MessageEdit(
        title=TITLE,
        text="Українською\n1. 4K · ▶️ стрім",
        buttons=NUMBERED,
        card=NEWER,
    )
    try:
        portal.call(world.messenger.edit, world.sent, change)
    except Exception as error:
        world.error = error


@then("картку надіслано один раз і її виправлено editMessageText з новим HTML:")
def card_edited(world: World, docstring: str) -> None:
    assert world.calls() == ["sendRichMessage", "editMessageText"], world.calls()
    body = _rich(world, "editMessageText")
    assert body["message_id"] == 1
    assert _normal(body["rich_message"]["html"]) == docstring
    assert body["rich_message"]["media"] == POSTER_MEDIA
    assert "poster" in body["__files__"]
    assert "text" not in body


@then(
    'старе повідомлення виправлено звичайним editMessageText з номерами й рядком "slate · info"'
)
def old_edited(world: World) -> None:
    assert world.calls() == ["sendMessage", "editMessageText"], world.calls()
    body = _rich(world, "editMessageText")
    assert body["message_id"] == 1
    assert body["text"] == (
        f"<b>{TITLE}</b>\nslate · info\n\nУкраїнською\n1. 4K · ▶️ стрім"
    )
    assert "rich_message" not in body
    keyboard = body["reply_markup"]["inline_keyboard"]
    assert [b["text"] for row in keyboard for b in row] == ["1", "⏳ Чекати"]
