"""Вхід власного бота Telegram: getUpdates (long polling) → ті самі use case-и чату.

Позиція в потоці пишеться в базу після кожного обробленого оновлення, тож перезапуск нічого не губить
і не повторює. Текст повідомлень, імена й токен у лог не йдуть: з винятків — лише назва типу.
"""

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass, field
from datetime import timedelta
from http import HTTPStatus
from typing import Any, Protocol

from application.chat.commands import command_menu
from application.chat.use_cases import ChatPerson, HandleChatClick, HandleChatMessage
from application.ports.chat_messages import ChatMessagesUnitOfWork
from application.ports.chat_updates import UpdateOffset, UpdateOffsetsUnitOfWork
from application.ports.clock import Clock
from application.ports.messenger import MessengerUnavailable
from infrastructure.telegram.api import request

logger = logging.getLogger(__name__)

POLL_SECONDS = 25  # скільки Telegram тримає запит, доки нема оновлень
ANSWER_TIMEOUT_SECONDS = 10.0
ANSWER_LIMIT = 16 * 1024 * 1024  # пачка — до 100 оновлень
MAX_PAUSE_SECONDS = 30
HANDLE_ATTEMPTS = 5
# Після тижня без оновлень Telegram нумерує їх заново з довільного числа, тож стара позиція
# сховала б нові. Самі оновлення він тримає лише добу.
OFFSET_TTL = timedelta(days=7)
STALE_BUTTON = "Кнопка застаріла"
_COMMAND_AT_BOT = re.compile(r"^(/\w+)@(\w+)(?=\s|$)", re.ASCII)


class UpdatesUnitOfWork(ChatMessagesUnitOfWork, UpdateOffsetsUnitOfWork, Protocol): ...


class _BotNameUnknown(Exception):
    """getMe не віддав імʼя бота: чия команда з `@`, ще невідомо."""


class _Retry(Exception):
    """Оновлення не оброблене: позиція лишається, спробуємо ще раз після паузи."""


@dataclass(kw_only=True)
class TelegramUpdates:
    token: str = field(repr=False)
    chat_id: str
    unit_of_work: Callable[[], UpdatesUnitOfWork]
    clock: Clock
    handle_message: HandleChatMessage
    handle_click: HandleChatClick
    sleep: Callable[[float], Awaitable[None]]
    # update_id і скільки разів не вдалось його обробити.
    _failed: tuple[int, int] = field(default=(0, 0), init=False)
    _bot_name: str = field(default="", init=False)

    @property
    def _bot_id(self) -> str:
        return self.token.partition(":")[0]

    async def run(self, stop: asyncio.Event) -> None:
        """Працює до `stop`; оновлення, що обробляється, дочекується."""
        failures = 0
        menu_pending = True
        while not stop.is_set():
            if menu_pending:
                menu_pending = not await _unless(stop, self._register_menu())
            ok = False
            try:
                ok = await self._poll(stop)
            except _Retry:
                pass
            except Exception as error:  # база недоступна абощо: процес не падає
                logger.warning("Telegram: збій читання: %s", type(error).__name__)
            if ok:
                failures = 0
            elif not stop.is_set():
                pause = min(2**failures, MAX_PAUSE_SECONDS)
                failures += 1
                await _unless(stop, _wait(self.sleep(pause)))

    async def _register_menu(self) -> bool:
        """Меню «/» з описами; Telegram замінює список цілком. `False` — не відповів, спробуємо ще."""
        commands = [
            {"command": name, "description": description}
            for name, description in command_menu()
        ]
        try:
            status, answer = await self._call(
                "setMyCommands",
                {"commands": commands},
                wait_seconds=ANSWER_TIMEOUT_SECONDS,
            )
        except MessengerUnavailable:
            return False  # уже в лозі
        if status != HTTPStatus.OK:
            reason = str(answer.get("description")).replace(self.token, "…")
            logger.warning("Telegram setMyCommands: HTTP %d: %s", status, reason)
        return True

    async def _poll(self, stop: asyncio.Event) -> bool:
        """Один getUpdates і обробка пачки; `False` — Telegram не віддав оновлень через збій."""
        body: dict[str, Any] = {
            "timeout": POLL_SECONDS,
            "allowed_updates": ["message", "callback_query"],
        }
        if (offset := await self._offset()) is not None:
            body["offset"] = offset
        response = await _unless(
            stop,
            self._call("getUpdates", body, wait_seconds=POLL_SECONDS + 10),
        )
        if response is None:
            return False
        status, answer = response
        updates = answer.get("result")
        if status == HTTPStatus.CONFLICT:
            logger.error(
                "Telegram getUpdates: HTTP 409 — бота вже читає хтось інший (другий процес, "
                "інша програма чи вебхук). Лиши одного читача."
            )
            return False
        if status != HTTPStatus.OK or not isinstance(updates, list):
            logger.warning("Telegram getUpdates: HTTP %d без списку оновлень", status)
            return False
        for update in updates:
            if stop.is_set():
                break
            await self._process(update)
        return True

    async def _process(self, update: object) -> None:
        if not isinstance(update, dict) or not isinstance(
            update_id := update.get("update_id"), int
        ):
            return
        failure = None
        try:
            await self._dispatch(update)
        except MessengerUnavailable:
            # Відповідь не пройшла, але дію вже могло бути виконано: не повторюємо.
            logger.warning("Telegram: відповідь на оновлення %d не пройшла", update_id)
        except Exception as error:
            failure = type(error).__name__
        if failure is not None:
            self._count_failure(update_id, failure)
        await self._save_offset(update_id + 1)

    def _count_failure(self, update_id: int, failure: str) -> None:
        """`_Retry`, доки спроби не вичерпано; потім оновлення пропускаємо."""
        failed, attempts = self._failed
        attempts = attempts + 1 if failed == update_id else 1
        self._failed = (update_id, attempts)
        logger.warning(
            "Telegram: оновлення %d, спроба %d: %s", update_id, attempts, failure
        )
        if attempts < HANDLE_ATTEMPTS:
            raise _Retry
        logger.error("Telegram: оновлення %d пропущено", update_id)

    async def _dispatch(self, update: dict[str, Any]) -> None:
        if isinstance(message := update.get("message"), dict):
            await self._message(message)
        elif isinstance(query := update.get("callback_query"), dict):
            await self._click(query)

    async def _message(self, message: dict[str, Any]) -> None:
        person = _person(message.get("from"))
        text = message.get("text")
        if not self._ours(message) or person is None:
            return
        if not isinstance(text, str) or not text.strip():
            return
        if (command := _COMMAND_AT_BOT.match(text)) is not None:
            if command[2].lower() != await self._username():
                return  # команда іншому боту
            text = command[1] + text[command.end() :]
        await self.handle_message.execute(
            person,
            text,
            message_id=_message_id(message),
            reply_to=_message_id(message.get("reply_to_message")),
        )

    async def _username(self) -> str:
        """Імʼя цього бота малими літерами; питаємо раз, коли вперше знадобиться."""
        if not self._bot_name:
            try:
                status, answer = await self._call(
                    "getMe", {}, wait_seconds=ANSWER_TIMEOUT_SECONDS
                )
            except MessengerUnavailable:
                # Не «відповідь не пройшла»: дії ще не було, оновлення треба повторити.
                raise _BotNameUnknown from None
            bot = answer.get("result")
            name = bot.get("username") if isinstance(bot, dict) else None
            if status != HTTPStatus.OK or not isinstance(name, str) or not name:
                raise _BotNameUnknown
            self._bot_name = name.lower()
        return self._bot_name

    async def _click(self, query: dict[str, Any]) -> None:
        person = _person(query.get("from"))
        if not self._ours(query.get("message")) or person is None:
            return
        key = query.get("data")
        data = None
        if isinstance(key, str):
            async with self.unit_of_work() as tx:
                data = await tx.chat_messages.button_data(key, now=self.clock.now())
        stale = {"text": STALE_BUTTON, "show_alert": True} if data is None else {}
        await self._answer({"callback_query_id": query.get("id"), **stale})
        if data is not None:
            await self.handle_click.execute(person, dict(data))

    async def _answer(self, body: dict[str, Any]) -> None:
        """Прибирає годинник на кнопці. Невдача не спиняє дію: давнє натискання Telegram не приймає."""
        try:
            status, _ = await self._call(
                "answerCallbackQuery", body, wait_seconds=ANSWER_TIMEOUT_SECONDS
            )
        except MessengerUnavailable:
            return  # уже в лозі
        if status != HTTPStatus.OK:
            logger.warning("Telegram answerCallbackQuery: HTTP %d", status)

    def _ours(self, message: object) -> bool:
        """Повідомлення з групи з налаштувань."""
        chat = message.get("chat") if isinstance(message, dict) else None
        return isinstance(chat, dict) and str(chat.get("id")) == self.chat_id

    async def _call(
        self, method: str, body: dict[str, Any], *, wait_seconds: float
    ) -> tuple[int, dict[str, Any]]:
        return await request(
            self.token,
            method,
            json.dumps(body).encode("utf-8"),
            wait_seconds=wait_seconds,
            limit=ANSWER_LIMIT,
        )

    async def _offset(self) -> int | None:
        async with self.unit_of_work() as tx:
            offset = await tx.update_offsets.load(self._bot_id)
        if offset is None or self.clock.now() - offset.saved_at >= OFFSET_TTL:
            return None
        return offset.next_update_id

    async def _save_offset(self, next_update_id: int) -> None:
        async with self.unit_of_work() as tx:
            await tx.update_offsets.save(
                self._bot_id, UpdateOffset(next_update_id, self.clock.now())
            )
            await tx.commit()


def _message_id(message: object) -> str | None:
    value = message.get("message_id") if isinstance(message, dict) else None
    return str(value) if isinstance(value, int) else None


def _person(sender: object) -> ChatPerson | None:
    """Людина, а не бот; імʼя — імʼя й прізвище, а без них username."""
    if not isinstance(sender, dict) or sender.get("is_bot") is not False:
        return None
    if not isinstance(chat_user_id := sender.get("id"), int):
        return None
    parts = (sender.get("first_name"), sender.get("last_name"))
    name = " ".join(p for p in parts if isinstance(p, str) and p)
    return ChatPerson(str(chat_user_id), name or str(sender.get("username") or ""))


async def _wait(pause: Awaitable[None]) -> None:
    await pause


async def _unless[T](stop: asyncio.Event, work: Coroutine[Any, Any, T]) -> T | None:
    """Результат `work`, або `None`, якщо раніше спрацював `stop`."""
    task = asyncio.ensure_future(work)
    halt = asyncio.ensure_future(stop.wait())
    try:
        await asyncio.wait({task, halt}, return_when=asyncio.FIRST_COMPLETED)
        return task.result() if task.done() else None
    finally:
        task.cancel()
        halt.cancel()
        await asyncio.gather(task, halt, return_exceptions=True)
