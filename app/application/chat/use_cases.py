"""Use case-и чату: людина пише або натискає кнопку; перевіряємо хто це й чи може, потім відповідаємо через Messenger."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.access_log import AccessLog
from application.ports.messenger import Messenger
from application.ports.users import IdentityUnitOfWork
from domain.identity.access import ACTION_ROLES, Action
from domain.identity.role import Role


@dataclass(frozen=True, slots=True)
class ChatPerson:
    """Людина, що пише: id в каналі від перевіреного notificator. Ім'я не потрібне й не зберігається."""

    chat_user_id: str


class HandleChatMessage:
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

    async def execute(self, person: ChatPerson, text: str) -> None:
        return None


class HandleChatClick:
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

    async def execute(self, person: ChatPerson, data: object) -> None:
        return None
