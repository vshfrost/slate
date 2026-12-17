"""`/log <назва>`: ручний запис перегляду."""

from collections.abc import Callable
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.messenger import Messenger
from application.ports.viewing import View, ViewingUnitOfWork
from application.watched import replies
from domain.identity.ids import UserId


@dataclass(frozen=True, kw_only=True)
class LogView:
    uow: Callable[[], ViewingUnitOfWork]
    messenger: Messenger
    clock: Clock
    ids: IdGenerator

    async def execute(self, user_id: UserId, title: str) -> None:
        title = " ".join(title.split())
        if not title:
            await self.messenger.send(replies.message(replies.LOG_USAGE))
            return
        async with self.uow() as tx:
            await tx.viewing.add_view(
                View(
                    id=self.ids.new(),
                    user_id=user_id,
                    title=title,
                    quality="",
                    tracker="",
                    info_hash="",
                    watched_at=self.clock.now(),
                )
            )
            await tx.commit()
        await self.messenger.send(replies.message(replies.logged(title)))
