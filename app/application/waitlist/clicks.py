"""Кнопки листа очікування: «прибрати» і відповіді на повідомлення про роздачу."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue
from application.ports.messenger import Messenger
from application.ports.searches import SearchUnitOfWork
from application.ports.waitlist import WaitlistUnitOfWork
from application.waitlist.show import WaitList
from domain.identity.access import Action
from domain.identity.ids import UserId


@dataclass(frozen=True, kw_only=True)
class WaitClicks:
    uow: Callable[[], WaitlistUnitOfWork]
    searches: Callable[[], SearchUnitOfWork]
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    ids: IdGenerator
    listing: WaitList

    async def execute(
        self, action: Action, data: Mapping[str, object], user_id: UserId
    ) -> bool:
        return False
