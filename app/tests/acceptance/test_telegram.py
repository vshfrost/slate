"""Кроки для features/telegram_*.feature: адаптер Messenger проти фейкового Bot API."""

import html
import http.client
import logging
import re
import traceback
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.ports.messenger import (
    Button,
    MessageEdit,
    MessengerUnavailable,
    OutgoingMessage,
    SentMessage,
)
from domain.identity.access import Action
from domain.identity.ids import UserId
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.telegram.messenger import TelegramMessenger
from tests.support.bot_api import FakeBotApi, refusal
from tests.support.clock import FakeClock
from tests.support.telegram import register_person

scenarios(
    "features/telegram_send.feature",
    "features/telegram_edit.feature",
    "features/telegram_errors.feature",
)

TOKEN = "123456:bot-token-for-bdd"  # noqa: S105 — тестовий, не секрет
CHAT = "-1001234567890"
PERSON = "00000000-0000-0000-0000-000000000042"
POSTER = "https://image.example/poster.jpg"
OTHER_POSTER = "https://image.example/other.jpg"
LONG_ARG = "довгі дані кнопки " * 10
BUTTON = Button(text="Далі", action=Action.PAGE, args={"search": "s1", "page": 2})


@dataclass
class World:
    api: FakeBotApi
    uow: UnitOfWorkFactory
    messenger: TelegramMessenger
    pauses: list[float] = field(default_factory=list)
    sent: SentMessage | None = None
    text: str = ""
    error: Exception | None = None
    sent_calls: int = 0

    def calls(self) -> list[str]:
        return [method for method, _ in self.api.calls]

    def after_send(self) -> list[tuple[str, dict[str, Any]]]:
        assert self.error is None, repr(self.error)
        return self.api.calls[self.sent_calls :]

    def only(self, method: str) -> dict[str, Any]:
        assert self.error is None, repr(self.error)
        bodies = self.api.bodies(method)
        assert len(bodies) == 1, self.calls()
        return bodies[0]


@pytest.fixture
def world(
    monkeypatch: pytest.MonkeyPatch, engine: AsyncEngine, clock: FakeClock
) -> World:
    api = FakeBotApi(TOKEN)
    monkeypatch.setattr(urllib.request, "urlopen", api.urlopen)
    uow = unit_of_work_factory(engine)
    pauses: list[float] = []

    async def sleep(seconds: float) -> None:
        pauses.append(seconds)

    pause: Callable[[float], Awaitable[None]] = sleep
    messenger = TelegramMessenger(
        token=TOKEN,
        chat_id=CHAT,
        unit_of_work=uow,
        clock=clock,
        sleep=pause,
    )
    return World(api=api, uow=uow, messenger=messenger, pauses=pauses)


def send(world: World, portal: BlockingPortal, **fields: Any) -> None:
    message = OutgoingMessage(**{"title": "Заголовок", "text": "Текст", **fields})
    world.text = message.text
    try:
        world.sent = portal.call(world.messenger.send, message)
    except Exception as error:  # крок «Тоді» перевіряє, що саме сталося
        world.error = error
    world.sent_calls = len(world.api.calls)


def edit(world: World, portal: BlockingPortal, change: MessageEdit) -> None:
    assert world.sent is not None, repr(world.error)
    try:
        portal.call(world.messenger.edit, world.sent, change)
    except Exception as error:
        world.error = error


def keys(body: dict[str, Any]) -> list[str]:
    return [
        b["callback_data"]
        for row in body["reply_markup"]["inline_keyboard"]
        for b in row
    ]


def labels(body: dict[str, Any]) -> list[str]:
    return [b["text"] for row in body["reply_markup"]["inline_keyboard"] for b in row]


def button_data(world: World, portal: BlockingPortal, key: str) -> object:
    async def read() -> object:
        async with world.uow() as tx:
            return await tx.chat_messages.button_data(key)

    return portal.call(read)


def page(title: str, text: str) -> str:
    return f"<b>{title}</b>\nslate · info\n\n{text}"


# --- надсилання


@when(
    parsers.parse('надсилаємо повідомлення з заголовком "{title}" і текстом "{body}"')
)
def send_titled(world: World, portal: BlockingPortal, title: str, body: str) -> None:
    send(world, portal, title=title, text=body)


@when(
    parsers.parse("надсилаємо повідомлення з картинкою й текстом на {size:d} символів")
)
def send_photo(world: World, portal: BlockingPortal, size: int) -> None:
    send(world, portal, text="я" * size, image=POSTER, buttons=((BUTTON,),))


@when(parsers.parse("надсилаємо повідомлення з текстом на {size:d} символів"))
def send_long(world: World, portal: BlockingPortal, size: int) -> None:
    send(world, portal, text="я" * size)


@given(parsers.parse('Telegram відмовляє в "{method}" кодом {status:d}'))
def method_refused(world: World, method: str, status: int) -> None:
    world.api.answer(method, refusal(status, "Bad Request: wrong file"))


@then(parsers.parse("пішло одне sendMessage з текстом:"))
def one_message(world: World, docstring: str) -> None:
    assert world.only("sendMessage")["text"] == docstring


@then("воно йде в групу бота як HTML без превʼю")
def html_to_group(world: World) -> None:
    body = world.only("sendMessage")
    assert body["chat_id"] == CHAT
    assert body["parse_mode"] == "HTML"
    assert body["disable_web_page_preview"] is True
    assert "reply_markup" not in body


@then(parsers.parse('викликано лише "{methods}"'))
def only_methods(world: World, methods: str) -> None:
    assert world.error is None, repr(world.error)
    assert world.calls() == methods.split(", ")


@then("фото несе картинку, підпис з усім текстом і кнопки")
def photo_with_caption(world: World) -> None:
    body = world.only("sendPhoto")
    assert body["photo"] == POSTER
    assert body["caption"] == page("Заголовок", world.text)
    assert body["parse_mode"] == "HTML"
    assert labels(body) == ["Далі"]


@then("фото без підпису й кнопок")
def bare_photo(world: World) -> None:
    assert world.only("sendPhoto") == {"chat_id": CHAT, "photo": POSTER}


@then("повідомлення несе весь текст і кнопки")
def message_with_text(world: World) -> None:
    body = world.only("sendMessage")
    assert body["text"] == page("Заголовок", world.text)
    assert labels(body) == ["Далі"]


@then(
    parsers.parse(
        'видимих символів у повідомленні {size:d} і воно закінчується на "{mark}"'
    )
)
def truncated(world: World, size: int, mark: str) -> None:
    body = world.only("sendMessage")
    visible = html.unescape(re.sub(r"<[^>]*>", "", body["text"]))
    assert len(visible) == size
    assert visible.endswith(mark)


# --- кнопки й правки


@when("надсилаємо повідомлення з кнопкою, дані якої довші за 64 байти")
def send_long_button(world: World, portal: BlockingPortal) -> None:
    button = Button(text="Далі", action=Action.PICK, args={"q": LONG_ARG, "n": 3})
    send(world, portal, buttons=((button,),))


@then("callback_data кнопки не довші за 64 байти")
def short_key(world: World) -> None:
    (key,) = keys(world.only("sendMessage"))
    assert len(key.encode("utf-8")) <= 64


@then("за callback_data slate віддає дію й усі дані кнопки")
def data_by_key(world: World, portal: BlockingPortal) -> None:
    (key,) = keys(world.only("sendMessage"))
    assert button_data(world, portal, key) == {"action": "pick", "q": LONG_ARG, "n": 3}


@given("надіслане повідомлення з кнопкою")
def sent_message(world: World, portal: BlockingPortal) -> None:
    send(world, portal, buttons=((BUTTON,),))


@given("надіслане фото з підписом")
def sent_photo(world: World, portal: BlockingPortal) -> None:
    send(world, portal, image=POSTER, buttons=((BUTTON,),))


@given("надіслані фото й окремий довгий текст")
def sent_pair(world: World, portal: BlockingPortal) -> None:
    send(world, portal, text="я" * 1100, image=POSTER, buttons=((BUTTON,),))


@given("Telegram каже, що повідомлення не змінено")
def not_modified(world: World) -> None:
    world.api.answer(
        "editMessageText", refusal(400, "Bad Request: message is not modified")
    )


@when(parsers.parse('міняємо лише текст на "{body}"'))
def change_text(world: World, portal: BlockingPortal, body: str) -> None:
    edit(world, portal, MessageEdit(text=body))


@when(parsers.parse("міняємо лише текст на {size:d} символів"))
def change_long_text(world: World, portal: BlockingPortal, size: int) -> None:
    world.text = "ю" * size
    edit(world, portal, MessageEdit(text=world.text))


@when("міняємо лише кнопки")
def change_buttons(world: World, portal: BlockingPortal) -> None:
    button = Button(text="Інша", action=Action.PICK, args={"n": 1})
    edit(world, portal, MessageEdit(buttons=((button,),)))


@when("нічого не міняємо")
def change_nothing(world: World, portal: BlockingPortal) -> None:
    edit(world, portal, MessageEdit())


@when(parsers.parse('міняємо лише заголовок на "{title}"'))
def change_title(world: World, portal: BlockingPortal, title: str) -> None:
    edit(world, portal, MessageEdit(title=title))


@when("міняємо лише картинку")
def change_image(world: World, portal: BlockingPortal) -> None:
    edit(world, portal, MessageEdit(image=OTHER_POSTER))


@when(parsers.parse('міняємо картинку й текст на "{body}"'))
def change_image_and_text(world: World, portal: BlockingPortal, body: str) -> None:
    edit(world, portal, MessageEdit(image=OTHER_POSTER, text=body))


@when("міняємо текст повідомлення, якого slate не надсилав")
def edit_unknown(world: World, portal: BlockingPortal) -> None:
    world.sent = SentMessage("unknown")
    edit(world, portal, MessageEdit(text="новий"))


@then(
    parsers.parse(
        'editMessageText несе старий заголовок, текст "{body}" і ту саму кнопку'
    )
)
def text_edited(world: World, portal: BlockingPortal, body: str) -> None:
    ((method, call),) = world.after_send()
    assert method == "editMessageText"
    assert (call["chat_id"], call["message_id"]) == (CHAT, 1)
    assert call["text"] == page("Заголовок", body)
    assert labels(call) == ["Далі"]
    (key,) = keys(call)
    assert button_data(world, portal, key) == {
        "action": "page",
        "search": "s1",
        "page": 2,
    }


@then("editMessageText несе старі заголовок і текст та нову кнопку")
def buttons_edited(world: World) -> None:
    ((method, call),) = world.after_send()
    assert method == "editMessageText"
    assert call["text"] == page("Заголовок", "Текст")
    assert labels(call) == ["Інша"]


@then("за callback_data старої кнопки віддаються старі дані")
def old_key(world: World, portal: BlockingPortal) -> None:
    (key,) = keys(world.only("sendMessage"))
    assert button_data(world, portal, key) == {
        "action": "page",
        "search": "s1",
        "page": 2,
    }


@then("після надсилання викликів нема")
def nothing_called(world: World) -> None:
    assert world.after_send() == []


@then(
    parsers.parse('editMessageCaption несе заголовок "{title}", старий текст і кнопку')
)
def caption_edited(world: World, title: str) -> None:
    ((method, call),) = world.after_send()
    assert method == "editMessageCaption"
    assert call["message_id"] == 1
    assert call["caption"] == page(title, "Текст")
    assert labels(call) == ["Далі"]


@then("editMessageMedia несе нову картинку, старий підпис і кнопку")
def media_edited(world: World) -> None:
    ((method, call),) = world.after_send()
    assert method == "editMessageMedia"
    assert call["media"] == {
        "type": "photo",
        "media": OTHER_POSTER,
        "caption": page("Заголовок", "Текст"),
        "parse_mode": "HTML",
    }
    assert labels(call) == ["Далі"]


@then(parsers.parse('викликано після надсилання "{methods}"'))
def methods_after_send(world: World, methods: str) -> None:
    assert [method for method, _ in world.after_send()] == methods.split(", ")


@then("повідомлення несе весь текст і кнопки, а фото лишається без підпису")
def text_moved_out(world: World) -> None:
    message = world.only("sendMessage")
    assert message["text"] == page("Заголовок", world.text)
    assert labels(message) == ["Далі"]
    caption = world.only("editMessageCaption")
    assert "caption" not in caption
    assert "reply_markup" not in caption


@then(
    parsers.parse('editMessageMedia править фото, а editMessageText — текст "{body}"')
)
def pair_edited(world: World, body: str) -> None:
    calls = dict(world.after_send())
    assert sorted(calls) == ["editMessageMedia", "editMessageText"]
    assert calls["editMessageMedia"]["message_id"] == 1
    assert calls["editMessageMedia"]["media"] == {
        "type": "photo",
        "media": OTHER_POSTER,
    }
    assert calls["editMessageText"]["message_id"] == 2
    assert calls["editMessageText"]["text"] == page("Заголовок", body)
    assert labels(calls["editMessageText"]) == ["Далі"]


@then("правка пройшла без помилки")
def edit_ok(world: World) -> None:
    assert [method for method, _ in world.after_send()] == ["editMessageText"]


@then("канал недоступний і викликів нема")
def unknown_refused(world: World) -> None:
    assert isinstance(world.error, MessengerUnavailable), repr(world.error)
    assert world.api.calls == []


# --- тег і помилки


@given(parsers.parse('людина {chat_user_id:d} з імʼям "{name}"'))
def person(
    portal: BlockingPortal, engine: AsyncEngine, chat_user_id: int, name: str
) -> None:
    register_person(portal, engine, str(chat_user_id), PERSON, name)


@when("надсилаємо повідомлення з тегом цієї людини")
@when("надсилаємо повідомлення з тегом незнайомої людини")
def send_mention(world: World, portal: BlockingPortal) -> None:
    send(world, portal, mention=UserId(UUID(PERSON)))


@then(parsers.re(r'текст починається з "(?P<start>.+)"'))
def starts_with(world: World, start: str) -> None:
    assert world.only("sendMessage")["text"] == f"{start}\n{page('Заголовок', 'Текст')}"


@then("текст без тегу")
def no_mention(world: World) -> None:
    assert world.only("sendMessage")["text"] == page("Заголовок", "Текст")


def too_many(retry_after: int) -> tuple[int, dict[str, Any]]:
    return 429, {"ok": False, "parameters": {"retry_after": retry_after}}


@given(parsers.parse("Telegram двічі відповідає 429 з retry_after {seconds:d}"))
def twice_limited(world: World, seconds: int) -> None:
    world.api.answer("sendMessage", too_many(seconds), too_many(seconds))


@given(parsers.parse("Telegram завжди відповідає 429 з retry_after {seconds:d}"))
def always_limited(world: World, seconds: int) -> None:
    world.api.answer("sendMessage", *[too_many(seconds)] * 20)


@given("Telegram відповідає 400 з токеном в описі")
def refuses_with_token(world: World) -> None:
    world.api.answer("sendMessage", refusal(400, f"Bad Request: bot{TOKEN}"))


@given("Telegram відповідає 500")
def server_error(world: World) -> None:
    world.api.answer("sendMessage", refusal(500, "Internal Server Error"))


@given("Telegram недоступний по мережі")
def network_down(world: World) -> None:
    world.api.answer("sendMessage", urllib.error.URLError(f"no route to /bot{TOKEN}/"))


@given("Telegram падає з адресою запиту в помилці")
def url_in_error(world: World) -> None:
    world.api.answer("sendMessage", http.client.InvalidURL(f"/bot{TOKEN}/sendMessage"))


@when("надсилаємо повідомлення")
def send_plain(
    world: World, portal: BlockingPortal, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    send(world, portal)


@then(parsers.parse('паузи були "{pauses}" і викликів {count:d}'))
def paused(world: World, pauses: str, count: int) -> None:
    assert world.pauses == [float(p) for p in pauses.split(", ")]
    assert len(world.api.calls) == count


@then("надсилання вдалося")
def sent_ok(world: World) -> None:
    assert world.error is None, repr(world.error)
    assert world.sent is not None


@then("канал недоступний")
def unavailable(world: World) -> None:
    assert isinstance(world.error, MessengerUnavailable), repr(world.error)


@then(parsers.parse("викликів {count:d}"))
def call_count(world: World, count: int) -> None:
    assert len(world.api.calls) == count


@then("токена нема ні в помилці, ні в лозі")
def no_token(world: World, caplog: pytest.LogCaptureFixture) -> None:
    error: BaseException | None = world.error
    assert error is not None
    assert TOKEN not in "".join(traceback.format_exception(error))
    assert error.__context__ is None
    assert error.__cause__ is None
    assert "Telegram" in caplog.text
    assert TOKEN not in caplog.text


# --- відповідь на повідомлення


@when("надсилаємо відповідь на надіслане повідомлення")
def send_reply(world: World, portal: BlockingPortal) -> None:
    assert world.sent is not None
    send(world, portal, reply_to=world.sent.id)


@when("надсилаємо відповідь на повідомлення, якого slate не надсилав")
def send_reply_unknown(world: World, portal: BlockingPortal) -> None:
    send(world, portal, reply_to="невідоме")


@given("це повідомлення видалено з чату")
def deleted_from_chat(world: World) -> None:
    world.api.deleted.add(1)


@then(parsers.parse("друге sendMessage відповідає на повідомлення {message_id:d}"))
def replies_to(world: World, message_id: int) -> None:
    assert world.error is None, repr(world.error)
    _, second = world.api.bodies("sendMessage")
    assert second.get("reply_parameters") == {
        "message_id": message_id,
        "allow_sending_without_reply": True,
    }


@then("відповідь просила Telegram не падати без оригіналу й прийшла без прив'язки")
def replied_unlinked(world: World) -> None:
    assert world.error is None, repr(world.error)
    asked = world.api.bodies("sendMessage")[-1]
    assert asked.get("reply_parameters") == {
        "message_id": 1,
        "allow_sending_without_reply": True,
    }
    _, body = world.api.delivered[-1]
    assert body["text"] == page("Заголовок", "Текст")
    assert "reply_parameters" not in body


@then("відповідь прийшла без прив'язки й без помилки")
def replied_unlinked_plainly(world: World) -> None:
    assert world.error is None, repr(world.error)
    assert "reply_parameters" not in world.api.bodies("sendMessage")[-1]
