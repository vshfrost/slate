"""Use case-и чату: людина пише або натискає кнопку.

Порядок завжди один: хто це (нову людину реєструємо) → яка дія → чи вистачає ролі → виконання.
Роль перевіряється тут, у use case, на кожну дію, а не в HTTP-адаптері. Відповідь іде через Messenger.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from uuid import UUID

from application.chat import replies
from application.chat.commands import (
    button_command,
    command_argument,
    parse_command,
)
from application.chat.find_question import FindQuestion
from application.chat.origin import acting_from
from application.download.remove import DownloadClicks
from application.now.remove import NowClicks
from application.now.show import NowList
from application.ports.access_log import AccessLog
from application.ports.ids import IdGenerator
from application.ports.messenger import Messenger, OutgoingMessage
from application.ports.users import IdentityUnitOfWork
from application.search.clicks import SearchClicks
from application.search.start import StartSearch
from application.search.title_pick import TitlePick
from application.series.show import SeriesList
from application.series.stale import StaleQuestion
from application.waitlist.clicks import WaitClicks
from application.waitlist.show import WaitList
from application.watched.clicks import WatchedClicks
from application.watched.journal import LogList
from application.watched.notes import WatchedNotes
from application.watched.show import WatchedList
from domain.identity.access import ACTION_ROLES, Action, allowed
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.identity.role import Role
from domain.identity.user import ChatUserId, User
from domain.shared.errors import InvalidValue


@dataclass(frozen=True, slots=True)
class ChatPerson:
    """Людина, що пише: id й імʼя в каналі з оновлення бота. Імʼя — для історії переглянутого."""

    chat_user_id: str
    name: str = ""


_NAME_LENGTH = 64


@dataclass(frozen=True, kw_only=True)
class _ChatUseCase:
    uow: Callable[[], IdentityUnitOfWork]
    messenger: Messenger
    access_log: AccessLog
    ids: IdGenerator
    version: str
    policy: Mapping[Action, Role] = field(default_factory=lambda: ACTION_ROLES)
    # Канал, з якого приходять повідомлення цього обробника; `None` — не відомо.
    channel: Channel | None = None

    async def _sender(
        self, person: ChatPerson, *, register: bool = True
    ) -> User | None:
        """Користувач за id в каналі; нову людину реєструємо з роллю user і вітаємо.

        `None` — id хибний (лише лог) або людина нова, а `register` вимкнено.
        """
        try:
            chat_user_id = ChatUserId(person.chat_user_id)
        except InvalidValue:
            self.access_log.denied(
                chat_user_id=person.chat_user_id, action=None, reason="invalid_id"
            )
            return None
        name = " ".join(person.name.split())[:_NAME_LENGTH].strip()
        async with self.uow() as tx:
            user = await tx.users.find_by_chat_user_id(chat_user_id)
        if user is None:
            if not register:
                return None
            new = User(
                id=UserId(self.ids.new()), chat_user_id=chat_user_id, role=Role.USER
            )
            if await self._register(new, name):
                await self.messenger.send(replies.welcome(name))
                return new
            # Інше повідомлення тієї ж людини зареєструвало її першим.
            async with self.uow() as tx:
                user = await tx.users.find_by_chat_user_id(chat_user_id)
        if user is not None and name:
            async with self.uow() as tx:
                await tx.users.set_name(user.id, name)
                await tx.commit()
        return user

    async def _register(self, user: User, name: str) -> bool:
        async with self.uow() as tx:
            added = await tx.users.add(user, name=name)
            if added:
                await tx.commit()
        return added

    async def _permitted(self, user: User, action: Action) -> bool:
        """Чи вистачає ролі; відмову логуємо й відповідаємо «немає доступу»."""
        if allowed(user.role, action, self.policy):
            return True
        self.access_log.denied(
            chat_user_id=user.chat_user_id.value,
            action=action.value,
            reason="role",
        )
        await self.messenger.send(replies.no_access())
        return False

    async def _perform(self, user: User, action: Action) -> None:
        if await self._permitted(user, action):
            await self.messenger.send(self._reply_to(action))

    def _reply_to(self, action: Action) -> OutgoingMessage:
        # Нова дія — запис тут і в ACTION_ROLES.
        builders: dict[Action, Callable[[], OutgoingMessage]] = {
            Action.VERSION: lambda: replies.version(self.version),
        }
        return builders[action]()


@dataclass(frozen=True, kw_only=True)
class HandleChatMessage(_ChatUseCase):
    start_search: StartSearch
    now_list: NowList
    waitlist: WaitList
    watched_list: WatchedList
    watched_notes: WatchedNotes
    log_view: LogList
    series_list: SeriesList
    find_question: FindQuestion
    # Каталог показує тайтли кнопками, трекерів питають після вибору; `None` — шукати одразу за текстом.
    title_pick: TitlePick | None = None

    async def execute(
        self,
        person: ChatPerson,
        text: str,
        *,
        message_id: str | None = None,
        reply_to: str | None = None,
    ) -> None:
        """`message_id` — це повідомлення, `reply_to` — те, на яке людина відповіла."""
        with acting_from(self.channel):
            await self._handle(person, text, message_id, reply_to)

    async def _handle(
        self,
        person: ChatPerson,
        text: str,
        message_id: str | None,
        reply_to: str | None,
    ) -> None:
        # Натискання кнопки під полем вводу — те саме, що її команда: `/find` без назви чи `/now`.
        text = button_command(text) or text
        if not text.lstrip().startswith("/"):
            await self._chatter(person, text, reply_to)
            return
        user = await self._sender(person)
        if user is not None:
            await self._command(user, text, message_id)

    async def _chatter(
        self, person: ChatPerson, text: str, reply_to: str | None
    ) -> None:
        """Розмова в групі: бот озивається лише на відповідь на своє запитання."""
        user = await self._sender(person, register=False)
        if user is None or not text.strip() or reply_to is None:
            return
        if await self.find_question.claim(reply_to, user.id):
            await self._search(user, text)
        elif view_id := await self.watched_notes.claim_reply(reply_to, user.id):
            await self._write_note(user, view_id, text)

    async def _write_note(self, user: User, view_id: UUID, text: str) -> None:
        if await self._permitted(user, Action.NOTE):
            await self.watched_notes.write(view_id, text)

    async def _search(self, user: User, query: str) -> None:
        """Пошук за відповіддю на «Що шукати?»."""
        if await self._permitted(user, Action.SEARCH):
            if self.title_pick is not None:
                # Список тайтлів кнопок під полем вводу не несе, а запитання їх прибрало.
                await self.messenger.send(replies.searching_catalog())
            await self._start(user, query)

    async def _start(self, user: User, query: str) -> None:
        if self.title_pick is None:
            await self.start_search.execute(query, user.id, self.channel)
        else:
            await self.title_pick.offer(query, user.id)

    async def _command(self, user: User, text: str, message_id: str | None) -> None:
        action = parse_command(text)
        if action is None:
            await self.messenger.send(replies.unknown_command())
        elif not await self._permitted(user, action):
            return
        elif action is Action.SEARCH:
            await self._find(user, command_argument(text), message_id)
        elif action is Action.NOW:
            await self.now_list.show()
        elif action is Action.WAIT:
            await self.waitlist.show()
        elif action is Action.WATCHED:
            await self.watched_list.show()
        elif action is Action.SERIES:
            await self.series_list.show(
                admin=allowed(user.role, Action.UNWATCH, self.policy)
            )
        elif action is Action.LOG:
            await self.log_view.show()
        else:
            await self.messenger.send(self._reply_to(action))

    async def _find(self, user: User, query: str, message_id: str | None) -> None:
        if query:
            await self._start(user, query)
        else:
            await self.find_question.ask(user.id, reply_to=message_id)


@dataclass(frozen=True, kw_only=True)
class HandleChatClick(_ChatUseCase):
    search_clicks: SearchClicks
    download_clicks: DownloadClicks
    now_clicks: NowClicks
    wait_clicks: WaitClicks
    watched_clicks: WatchedClicks
    series_list: SeriesList
    title_pick: TitlePick | None = None
    series_stale: StaleQuestion | None = None

    async def execute(self, person: ChatPerson, data: object) -> None:
        with acting_from(self.channel):
            await self._handle(person, data)

    async def _handle(self, person: ChatPerson, data: object) -> None:
        user = await self._sender(person)
        if user is None:
            return
        action = _action_of(data)
        if action in _BUTTONS and isinstance(data, dict):
            if not await self._permitted(user, action):
                return
            if await self._press(user, action, data):
                return
        elif action is not None and action is not Action.SEARCH:
            await self._perform(user, action)
            return
        await self.messenger.send(replies.unknown_action())

    async def _press(self, user: User, action: Action, data: dict[str, object]) -> bool:
        """`False` — дані кнопки хибні."""
        if action is Action.TITLE:
            return self.title_pick is not None and await self.title_pick.choose(
                data, user.id, self.channel
            )
        if action in _SEARCH_BUTTONS:
            return await self.search_clicks.execute(action, data, user.id, self.channel)
        return await self._press_list(user, action, data)

    async def _press_list(
        self, user: User, action: Action, data: dict[str, object]
    ) -> bool:
        """Кнопки списків: скачування, `/now`, лист очікування, `/series`, `/watched`."""
        if action in _DOWNLOAD_BUTTONS:
            return await self.download_clicks.execute(action, data)
        if action in _NOW_BUTTONS:
            return await self.now_clicks.execute(action, data)
        if action in _WAIT_BUTTONS:
            return await self.wait_clicks.execute(action, data, user.id)
        if action is Action.UNWATCH:
            return await self.series_list.unwatch(data)
        if action in _STALE_BUTTONS:
            return self.series_stale is not None and await self.series_stale.press(
                action, data
            )
        return await self.watched_clicks.execute(action, data, user_id=user.id)


_SEARCH_BUTTONS = frozenset(
    {
        Action.PAGE,
        Action.PICK,
        Action.WAIT,
        Action.WAIT_ADD,
        Action.WAIT_NONE,
        Action.STREAM,
        Action.STREAM_YES,
        Action.DOWNLOAD,
    }
)

_DOWNLOAD_BUTTONS = frozenset({Action.ITEM, Action.REMOVE, Action.REMOVE_YES})


_NOW_BUTTONS = frozenset({Action.NOW, Action.STREAM_CARD, Action.DROP, Action.DROP_YES})

_WAIT_BUTTONS = frozenset(
    {
        Action.UNWAIT,
        Action.WAIT_STREAM,
        Action.WAIT_DOWNLOAD,
        Action.WAIT_KEEP,
        Action.WAIT_FOLLOW,
        Action.WAIT_STOP,
        Action.WAIT_RETRY,
        Action.WAIT_CONDITIONS,
    }
)

_WATCHED_BUTTONS = frozenset({Action.WATCHED, Action.NOTE, Action.LOG})

_TITLE_BUTTONS = frozenset({Action.TITLE})

_STALE_BUTTONS = frozenset({Action.STALE_KEEP, Action.STALE_STOP, Action.STALE_FIND})

_BUTTONS = (
    _SEARCH_BUTTONS
    | _DOWNLOAD_BUTTONS
    | _NOW_BUTTONS
    | _WAIT_BUTTONS
    | _WATCHED_BUTTONS
    | _TITLE_BUTTONS
    | _STALE_BUTTONS
    | {Action.UNWATCH}
)


def _action_of(data: object) -> Action | None:
    """Дія з даних кнопки `{"action": "<ім'я>"}`; усе інше — не дія."""
    if not isinstance(data, dict):
        return None
    name = data.get("action")
    if not isinstance(name, str):
        return None
    try:
        return Action(name)
    except ValueError:
        return None
