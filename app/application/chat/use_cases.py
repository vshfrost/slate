"""Use case-и чату: людина пише або натискає кнопку.

Порядок завжди один: хто це (невідомим нічого не розкриваємо) → яка дія → чи вистачає ролі → виконання.
Роль перевіряється тут, у use case, на кожну дію, а не в HTTP-адаптері. Відповідь іде через Messenger.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from application.chat import replies
from application.chat.commands import parse_command
from application.download.progress import DownloadsList
from application.download.remove import DownloadClicks
from application.now.remove import NowClicks
from application.now.show import NowList
from application.ports.access_log import AccessLog
from application.ports.messenger import Messenger, OutgoingMessage
from application.ports.users import IdentityUnitOfWork
from application.search.clicks import SearchClicks
from application.search.start import StartSearch
from application.watched.clicks import WatchedClicks
from application.watched.log import LogView
from application.watched.notes import WatchedNotes
from application.watched.show import WatchedList
from domain.identity.access import ACTION_ROLES, Action, allowed
from domain.identity.role import Role
from domain.identity.user import ChatUserId, User
from domain.shared.errors import InvalidValue


@dataclass(frozen=True, slots=True)
class ChatPerson:
    """Людина, що пише: id в каналі від перевіреного notificator. Ім'я не потрібне й не зберігається."""

    chat_user_id: str
    name: str = ""


@dataclass(frozen=True, kw_only=True)
class _ChatUseCase:
    uow: Callable[[], IdentityUnitOfWork]
    messenger: Messenger
    access_log: AccessLog
    version: str
    policy: Mapping[Action, Role] = field(default_factory=lambda: ACTION_ROLES)

    async def _known_user(self, person: ChatPerson) -> User | None:
        """Користувач за id в каналі; невідомій людині (чи хибному id) відповідаємо «немає доступу» й логуємо."""
        try:
            chat_user_id = ChatUserId(person.chat_user_id)
        except InvalidValue:
            user = None
        else:
            async with self.uow() as tx:
                user = await tx.users.find_by_chat_user_id(chat_user_id)
        if user is None:
            self.access_log.denied(
                chat_user_id=person.chat_user_id, action=None, reason="unknown_user"
            )
            await self.messenger.send(replies.no_access())
        return user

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
    downloads_list: DownloadsList
    now_list: NowList
    watched_list: WatchedList
    watched_notes: WatchedNotes
    log_view: LogView

    async def execute(self, person: ChatPerson, text: str) -> None:
        user = await self._known_user(person)
        if user is None:
            return
        action = parse_command(text)
        if action is Action.DOWNLOADS:
            if await self._permitted(user, action):
                await self.downloads_list.show()
        elif action is Action.NOW:
            if await self._permitted(user, action):
                await self.now_list.show()
        elif action is not None:
            await self._perform(user, action)
        elif not text.strip() or text.lstrip().startswith("/"):
            await self.messenger.send(replies.unknown_command())
        elif await self._permitted(user, Action.SEARCH):
            await self.start_search.execute(text)


@dataclass(frozen=True, kw_only=True)
class HandleChatClick(_ChatUseCase):
    search_clicks: SearchClicks
    download_clicks: DownloadClicks
    now_clicks: NowClicks
    watched_clicks: WatchedClicks

    async def execute(self, person: ChatPerson, data: object) -> None:
        user = await self._known_user(person)
        if user is None:
            return
        action = _action_of(data)
        if action in (Action.WATCHED, Action.NOTE) and isinstance(data, dict):
            if not await self.watched_clicks.execute(action, data, user):
                await self.messenger.send(replies.unknown_action())
            return
        if action in _SEARCH_BUTTONS and isinstance(data, dict):
            if not await self._permitted(user, action):
                return
            if await self.search_clicks.execute(action, data, user.id):
                return
        elif action in _DOWNLOAD_BUTTONS | _NOW_BUTTONS and isinstance(data, dict):
            if not await self._permitted(user, action):
                return
            buttons = (
                self.now_clicks if action in _NOW_BUTTONS else self.download_clicks
            )
            if await buttons.execute(action, data):
                return
        elif action is not None and action is not Action.SEARCH:
            await self._perform(user, action)
            return
        await self.messenger.send(replies.unknown_action())


_SEARCH_BUTTONS = frozenset(
    {
        Action.PAGE,
        Action.PICK,
        Action.WAIT,
        Action.CHECK,
        Action.STREAM,
        Action.DOWNLOAD,
    }
)

_DOWNLOAD_BUTTONS = frozenset(
    {Action.DOWNLOADS, Action.ITEM, Action.REMOVE, Action.REMOVE_YES}
)


_NOW_BUTTONS = frozenset({Action.NOW, Action.DROP, Action.DROP_YES})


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
