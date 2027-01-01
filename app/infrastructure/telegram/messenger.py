"""Адаптер Messenger на Telegram Bot API (свій бот slate).

Вигляд повідомлення: HTML, «slate · info», ліміти 4096 і 1024; результат пошуку — картка (`card.py`). Bot API не вміє
часткових правок, тож slate памʼятає, що зараз у кожному повідомленні, і дані його кнопок
(`ChatMessageRepository`); `SentMessage.id` — ключ цього запису. Токен стоїть в адресі запиту, тому
ні помилки HTTP-клієнта, ні відповідь Telegram далі адаптера й у лог не йдуть.
"""

import asyncio
import hashlib
import html
import json
import logging
import re
import secrets
from collections.abc import Awaitable, Callable, Mapping
from http import HTTPStatus
from typing import Any, Protocol

from application.ports.chat_messages import ChatMessagesUnitOfWork
from application.ports.clock import Clock
from application.ports.messenger import (
    Button,
    CardBlock,
    MessageEdit,
    MessengerUnavailable,
    OutgoingMessage,
    SentMessage,
)
from application.ports.users import IdentityUnitOfWork
from domain.identity.ids import UserId
from infrastructure.media.poster_frame import UNREADABLE, poster_frame
from infrastructure.telegram import card
from infrastructure.telegram.api import Body, download, multipart, request
from infrastructure.telegram.keyboard import reply_keyboard

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10.0
ATTEMPTS = 5  # скільки разів пробуємо, поки Telegram відповідає 429
ANSWER_LIMIT = 65536
TEXT_LIMIT = 4096  # Telegram рахує символи після розбору HTML
CAPTION_LIMIT = 1024  # те саме для підпису фото
TITLE_LIMIT = 300
NAME_LIMIT = 64
ELLIPSIS = "…"
POSTER_LIMIT = 10 * 1024 * 1024  # більший файл за постер не вважаємо
_TAG = re.compile(r"<[^>]*>")  # лише наші теги: усе від застосунку екрановане

type State = dict[str, Any]


class _PictureRefused(MessengerUnavailable):
    """Telegram відповів 400: для фото це картинка, яку він не може взяти."""


class TelegramUnitOfWork(IdentityUnitOfWork, ChatMessagesUnitOfWork, Protocol):
    pass


class TelegramMessenger:
    def __init__(
        self,
        *,
        token: str,
        chat_id: str,
        unit_of_work: Callable[[], TelegramUnitOfWork],
        clock: Clock,
        sleep: Callable[[float], Awaitable[None]],
    ) -> None:
        self._token = token
        self._chat_id = chat_id
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._sleep = sleep

    async def send(self, message: OutgoingMessage) -> SentMessage:
        key = secrets.token_urlsafe(12)
        if message.card is not None:
            return await self._send_card(key, message, message.card)
        keyboard, buttons = _keyboard(key, message.buttons)
        state: State = {
            "title": message.title,
            "text": message.text,
            "image": None,
            "mention": await self._mention(message.mention),
            "buttons": keyboard,
            "photo_id": None,
            "text_id": None,
        }
        # Дані кнопок є ще до відправки: їх можуть натиснути одразу.
        await self._save(key, state, buttons)
        rendered = _render(state)
        fits = _visible_length(rendered) <= CAPTION_LIMIT
        markup = _markup(keyboard)
        if not keyboard and message.keyboard_button is not None:
            markup = reply_keyboard()
        if message.silent:
            markup |= {"disable_notification": True}
        if message.image is not None:
            photo: dict[str, Any] = {"photo": message.image}
            if fits:
                photo |= _caption(rendered) | markup
            try:
                state["photo_id"] = await self._post_message("sendPhoto", photo)
                state["image"] = message.image
            except _PictureRefused:
                logger.warning("Telegram не взяв картинку: повідомлення йде без неї")
        if state["photo_id"] is None or not fits:
            state["text_id"] = await self._send_text(
                rendered, markup | await self._reply(message.reply_to)
            )
        await self._save(key, state)
        return SentMessage(id=key)

    async def ask(self, message: OutgoingMessage, *, reply_to: str | None) -> str:
        """`ForceReply`; `selective` відкриває поле відповіді згаданому й автору `reply_to`."""
        rendered = _render(
            {
                "title": message.title,
                "text": message.text,
                "mention": await self._mention(message.mention),
            }
        )
        body = _html(rendered) | {
            "reply_markup": {"force_reply": True, "selective": True}
        }
        if reply_to is not None:
            body["reply_parameters"] = {
                "message_id": int(reply_to),
                "allow_sending_without_reply": True,
            }
        return str(await self._post_message("sendMessage", body))

    async def edit(self, sent: SentMessage, change: MessageEdit) -> None:
        async with self._unit_of_work() as tx:
            stored = await tx.chat_messages.state(sent.id)
        if stored is None:
            raise MessengerUnavailable("Telegram: повідомлення невідоме чи застаріле")
        old = dict(stored)
        if old.get("rich"):
            await self._edit_card(sent.id, old, change)
            return
        new = dict(old)
        for name in ("title", "text", "image"):
            if (value := getattr(change, name)) is not None:
                new[name] = value
        buttons: dict[str, Mapping[str, str | int]] = {}
        if change.buttons:
            new["buttons"], buttons = _keyboard(sent.id, change.buttons)
        rendered = _render(new)
        content_changed = rendered != _render(old) or new["buttons"] != old["buttons"]
        image_changed = new["image"] != old["image"]
        if not content_changed and not image_changed:
            return
        if buttons:
            await self._save(sent.id, old, buttons)
        if old["photo_id"] is None:
            await self._edit_text_message(new, rendered, content_changed, image_changed)
        elif old["text_id"] is None:
            await self._edit_captioned(sent.id, old, new, rendered, image_changed)
        else:
            if image_changed:
                await self._edit_photo(new)
            if content_changed:
                await self._edit_text(new, rendered)
        await self._save(sent.id, new)

    async def _send_card(
        self, key: str, message: OutgoingMessage, blocks: tuple[CardBlock, ...]
    ) -> SentMessage:
        """Картка — одне rich-повідомлення; клавіатури під полем вводу вона не несе: правка її не дозволяє."""
        callbacks, buttons = _card_callbacks(key, blocks)
        state: State = {
            "title": message.title,
            "text": message.text,
            "image": message.image,
            "mention": await self._mention(message.mention),
            "buttons": [],
            "photo_id": None,
            "text_id": None,
            "rich": True,
            "card": card.serialize(blocks, callbacks),
            "html": "",
        }
        # Дані кнопок є ще до відправки: їх можуть натиснути одразу.
        await self._save(key, state, buttons)
        reply = await self._reply(message.reply_to)
        result = await self._rich("sendRichMessage", reply, state)
        state["text_id"] = _message_id(result)
        await self._save(key, state)
        return SentMessage(id=key)

    async def _edit_card(self, key: str, old: State, change: MessageEdit) -> None:
        new = dict(old)
        for name in ("title", "text", "image"):
            if (value := getattr(change, name)) is not None:
                new[name] = value
        buttons: dict[str, Mapping[str, str | int]] = {}
        if change.card is not None:
            callbacks, buttons = _card_callbacks(key, change.card)
            new["card"] = card.serialize(change.card, callbacks)
        shown = ("title", "card", "image")
        if all(new[name] == old[name] for name in shown):
            return
        if buttons:
            await self._save(key, old, buttons)
        await self._rich("editMessageText", {"message_id": new["text_id"]}, new)
        await self._save(key, new)

    async def _rich(
        self, method: str, extra: dict[str, Any], state: State
    ) -> dict[str, Any]:
        """Картка з постером; нема постера, не завантажився чи Telegram його не взяв — без нього."""
        poster = await self._poster(state["image"])

        async def attempt(with_poster: bytes | None) -> dict[str, Any]:
            rendered = card.render(
                state["title"],
                state["card"],
                state["mention"],
                poster=with_poster is not None,
            )
            body = extra | card.body(rendered, poster=with_poster is not None)
            files = (
                None if with_poster is None else {"poster": ("poster.jpg", with_poster)}
            )
            result = await self._call(method, body, files)
            state["html"] = rendered
            return result

        try:
            return await attempt(poster)
        except _PictureRefused:
            if poster is None:
                raise
            logger.warning("Telegram не взяв постер: картка йде без нього")
            return await attempt(None)

    async def _poster(self, url: str | None) -> bytes | None:
        if url is None:
            return None
        image = await download(url, wait_seconds=TIMEOUT_SECONDS, limit=POSTER_LIMIT)
        if image is None:
            return None
        try:
            return await asyncio.to_thread(poster_frame, image)
        except UNREADABLE:
            logger.warning("Постер не картинка: картка йде без нього")
            return None

    async def _edit_text_message(
        self, new: State, rendered: str, content_changed: bool, image_changed: bool
    ) -> None:
        if content_changed:
            await self._edit_text(new, rendered)
        if image_changed:
            # Фото в текстове повідомлення не вставити: воно йде окремим слідом.
            new["photo_id"] = await self._post_message(
                "sendPhoto", {"photo": new["image"]}
            )

    async def _edit_captioned(
        self, key: str, old: State, new: State, rendered: str, image_changed: bool
    ) -> None:
        keyboard = new["buttons"]
        fits = _visible_length(rendered) <= CAPTION_LIMIT
        if not fits:
            # Спершу текст окремо, тоді підпис прибирається: інакше його можна загубити.
            new["text_id"] = await self._send_text(rendered, _markup(keyboard))
            # Текст уже в чаті: повтор після збою не має слати його вдруге.
            await self._save(key, {**new, "image": old["image"]})
        if image_changed:
            await self._edit_photo(new, rendered if fits else None)
            return
        body: dict[str, Any] = {"message_id": new["photo_id"]}
        if fits:
            body |= _caption(rendered) | _markup(keyboard)
        await self._call("editMessageCaption", body)

    async def _edit_photo(self, state: State, caption: str | None = None) -> None:
        media = {"type": "photo", "media": state["image"]}
        body: dict[str, Any] = {"message_id": state["photo_id"], "media": media}
        if caption is not None:
            media |= _caption(caption)
            body |= _markup(state["buttons"])
        await self._call("editMessageMedia", body)

    async def _edit_text(self, state: State, rendered: str) -> None:
        await self._call(
            "editMessageText",
            {"message_id": state["text_id"], **_html(rendered)}
            | _markup(state["buttons"]),
        )

    async def _send_text(self, rendered: str, markup: dict[str, Any]) -> int:
        return await self._post_message("sendMessage", _html(rendered) | markup)

    async def _post_message(self, method: str, body: dict[str, Any]) -> int:
        return _message_id(await self._call(method, body))

    async def _call(
        self,
        method: str,
        body: dict[str, Any],
        files: Mapping[str, tuple[str, bytes]] | None = None,
    ) -> dict[str, Any]:
        data: bytes | Body
        if files:
            fields = {
                name: value if isinstance(value, str) else json.dumps(value)
                for name, value in {"chat_id": self._chat_id, **body}.items()
            }
            data = multipart(fields, files)
        else:
            data = json.dumps({"chat_id": self._chat_id, **body}).encode("utf-8")
        for attempt in range(1, ATTEMPTS + 1):
            status, answer = await request(
                self._token,
                method,
                data,
                wait_seconds=TIMEOUT_SECONDS,
                limit=ANSWER_LIMIT,
            )
            if status != HTTPStatus.TOO_MANY_REQUESTS or attempt == ATTEMPTS:
                break
            await self._sleep(_retry_after(answer))
        if status == HTTPStatus.OK and answer.get("ok") is True:
            result = answer.get("result")
            return result if isinstance(result, dict) else {}
        description = str(answer.get("description", ""))
        if (
            status == HTTPStatus.BAD_REQUEST
            and "message is not modified" in description
        ):
            return {}  # у чаті вже те, що треба
        logger.warning("Telegram %s: HTTP %d", method, status)
        error = (
            _PictureRefused
            if status == HTTPStatus.BAD_REQUEST
            else MessengerUnavailable
        )
        raise error(f"Telegram відповів HTTP {status}")

    async def _reply(self, key: str | None) -> dict[str, Any]:
        """Відповідь на наше повідомлення. Видалене з чату Telegram приймає без прив'язки, а не відмовляє."""
        if key is None:
            return {}
        async with self._unit_of_work() as tx:
            stored = await tx.chat_messages.state(key)
        if stored is None:
            return {}
        target = stored["text_id"] or stored["photo_id"]
        if target is None:
            return {}
        return {
            "reply_parameters": {
                "message_id": target,
                "allow_sending_without_reply": True,
            }
        }

    async def _mention(self, user_id: UserId | None) -> dict[str, Any] | None:
        """`None` — тегнути нема кого чи як: нема id Telegram або імені."""
        if user_id is None:
            return None
        async with self._unit_of_work() as tx:
            identity = await tx.users.chat_identity(user_id)
        if identity is None:
            return None
        chat_user_id, name = identity
        if not chat_user_id.value.isdecimal() or not name.strip():
            return None
        return {"id": int(chat_user_id.value), "name": name}

    async def _save(
        self,
        key: str,
        state: State,
        buttons: Mapping[str, Mapping[str, str | int]] | None = None,
    ) -> None:
        async with self._unit_of_work() as tx:
            await tx.chat_messages.save(
                key, created_at=self._clock.now(), state=state, buttons=buttons or {}
            )
            await tx.commit()


def _keyboard(
    key: str, rows: tuple[tuple[Button, ...], ...]
) -> tuple[list[list[dict[str, str]]], dict[str, Mapping[str, str | int]]]:
    """Клавіатура з короткими ключами замість даних і самі дані за ключами.

    Ключ залежить від даних: натискання старої кнопки після правки не стане іншою дією.
    """
    keyboard: list[list[dict[str, str]]] = []
    buttons: dict[str, Mapping[str, str | int]] = {}
    for row in rows:
        keys: list[dict[str, str]] = []
        for button in row:
            callback_data, data = _callback(key, button)
            buttons[callback_data] = data
            keys.append({"text": button.text, "callback_data": callback_data})
        keyboard.append(keys)
    return keyboard, buttons


def _callback(key: str, button: Button) -> tuple[str, dict[str, str | int]]:
    data: dict[str, str | int] = {"action": button.action.value, **button.args}
    digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode())
    return f"{key}.{digest.hexdigest()[:16]}", data


def _card_callbacks(
    key: str, blocks: tuple[CardBlock, ...]
) -> tuple[dict[int, list[str]], dict[str, Mapping[str, str | int]]]:
    """Ключі кнопок за номером блоку й дані за ключами."""
    callbacks: dict[int, list[str]] = {}
    buttons: dict[str, Mapping[str, str | int]] = {}
    for index, block in enumerate(blocks):
        for button in block.buttons:
            callback_data, data = _callback(key, button)
            callbacks.setdefault(index, []).append(callback_data)
            buttons[callback_data] = data
    return callbacks, buttons


def _message_id(result: dict[str, Any]) -> int:
    message_id = result.get("message_id")
    if not isinstance(message_id, int):
        raise MessengerUnavailable("Telegram не повернув id повідомлення")
    return message_id


def _render(state: State) -> str:
    title = html.escape(_cut(state["title"], TITLE_LIMIT), quote=False)
    head = f"<b>{title}</b>\nslate · info"
    if mention := state["mention"]:  # посилання сповіщає людину і без username
        name = html.escape(_cut(mention["name"], NAME_LIMIT), quote=False)
        head = f'<a href="tg://user?id={mention["id"]}">{name}</a>\n{head}'
    # Обрізаємо сирий текст до екранування, щоб не розрізати сутність.
    text = _cut(state["text"], TEXT_LIMIT - _visible_length(head) - 2)
    return f"{head}\n\n{html.escape(text, quote=False)}"


def _cut(text: str, size: int) -> str:
    return text if len(text) <= size else text[: max(size - 1, 0)] + ELLIPSIS


def _visible_length(markup: str) -> int:
    return len(html.unescape(_TAG.sub("", markup)))


def _caption(rendered: str) -> dict[str, str]:
    return {"caption": rendered, "parse_mode": "HTML"}


def _html(rendered: str) -> dict[str, Any]:
    return {"text": rendered, "parse_mode": "HTML", "disable_web_page_preview": True}


def _markup(keyboard: list[Any]) -> dict[str, Any]:
    return {"reply_markup": {"inline_keyboard": keyboard}} if keyboard else {}


def _retry_after(answer: Mapping[str, Any]) -> float:
    parameters = answer.get("parameters")
    value = parameters.get("retry_after") if isinstance(parameters, dict) else None
    return float(value) if isinstance(value, int | float) and value > 0 else 1.0
