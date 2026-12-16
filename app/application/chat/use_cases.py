"""Use case-и чату: людина пише або натискає кнопку.

Порядок завжди один: хто це (невідомим нічого не розкриваємо) → яка дія → чи вистачає ролі → виконання.
Роль перевіряється тут, у use case, на кожну дію, а не в HTTP-адаптері. Відповідь іде через Messenger.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.chat import replies
from application.chat.commands import parse_command
from application.ports.access_log import AccessLog
from application.ports.messenger import Messenger, OutgoingMessage
from application.ports.users import IdentityUnitOfWork
from application.search.clicks import SearchClicks
from application.search.start import StartSearch
from domain.identity.access import ACTION_ROLES, Action, allowed
from domain.identity.role import Role
from domain.identity.user import ChatUserId, User
from domain.shared.errors import InvalidValue


@dataclass(frozen=True, slots=True)
class ChatPerson:
    """Людина, що пише: id в каналі від перевіреного notificator. Ім'я не потрібне й не зберігається."""

    chat_user_id: str


class _ChatUseCase:
    def __init__(
        self,
        *,
        uow: Callable[[], IdentityUnitOfWork],
        messenger: Messenger,
        access_log: AccessLog,
        version: str,
        policy: Mapping[Action, Role] = ACTION_ROLES,
    ) -> None:
        self._uow = uow
        self._messenger = messenger
        self._access_log = access_log
        self._version = version
        self._policy = policy

    async def _known_user(self, person: ChatPerson) -> User | None:
        """Користувач за id в каналі; невідомій людині (чи хибному id) відповідаємо «немає доступу» й логуємо."""
        try:
            chat_user_id = ChatUserId(person.chat_user_id)
        except InvalidValue:
            user = None
        else:
            async with self._uow() as tx:
                user = await tx.users.find_by_chat_user_id(chat_user_id)
        if user is None:
            self._access_log.denied(
                chat_user_id=person.chat_user_id, action=None, reason="unknown_user"
            )
            await self._messenger.send(replies.no_access())
        return user

    async def _perform(self, user: User, action: Action) -> None:
        if not allowed(user.role, action, self._policy):
            self._access_log.denied(
                chat_user_id=user.chat_user_id.value,
                action=action.value,
                reason="role",
            )
            await self._messenger.send(replies.no_access())
            return
        await self._messenger.send(self._reply_to(action))

    def _reply_to(self, action: Action) -> OutgoingMessage:
        # Нова дія — запис тут і в ACTION_ROLES.
        builders: dict[Action, Callable[[], OutgoingMessage]] = {
            Action.VERSION: lambda: replies.version(self._version),
        }
        return builders[action]()


class HandleChatMessage(_ChatUseCase):
    def __init__(
        self,
        *,
        start_search: StartSearch,
        uow: Callable[[], IdentityUnitOfWork],
        messenger: Messenger,
        access_log: AccessLog,
        version: str,
        policy: Mapping[Action, Role] = ACTION_ROLES,
    ) -> None:
        super().__init__(
            uow=uow,
            messenger=messenger,
            access_log=access_log,
            version=version,
            policy=policy,
        )
        self._start_search = start_search

    async def execute(self, person: ChatPerson, text: str) -> None:
        user = await self._known_user(person)
        if user is None:
            return
        action = parse_command(text)
        if action is None:
            await self._messenger.send(replies.unknown_command())
            return
        await self._perform(user, action)


class HandleChatClick(_ChatUseCase):
    def __init__(
        self,
        *,
        search_clicks: SearchClicks,
        uow: Callable[[], IdentityUnitOfWork],
        messenger: Messenger,
        access_log: AccessLog,
        version: str,
        policy: Mapping[Action, Role] = ACTION_ROLES,
    ) -> None:
        super().__init__(
            uow=uow,
            messenger=messenger,
            access_log=access_log,
            version=version,
            policy=policy,
        )
        self._search_clicks = search_clicks

    async def execute(self, person: ChatPerson, data: object) -> None:
        user = await self._known_user(person)
        if user is None:
            return
        action = _action_of(data)
        if action is None:
            await self._messenger.send(replies.unknown_action())
            return
        await self._perform(user, action)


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
