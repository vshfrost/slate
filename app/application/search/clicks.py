"""Кнопки під результатом пошуку."""

from collections.abc import Callable, Mapping

from application.ports.clock import Clock
from application.ports.messenger import Messenger
from application.ports.searches import SearchUnitOfWork
from domain.identity.access import Action


class SearchClicks:
    def __init__(
        self,
        *,
        uow: Callable[[], SearchUnitOfWork],
        messenger: Messenger,
        clock: Clock,
    ) -> None:
        self._uow = uow
        self._messenger = messenger
        self._clock = clock

    async def execute(self, action: Action, data: Mapping[str, object]) -> None:
        return None
