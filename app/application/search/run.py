"""Задача пошуку: Prowlarr двома мовами → порада → «шукаю…» стає результатом."""

from collections.abc import Callable, Mapping

from application.ports.clock import Clock
from application.ports.job_queue import JsonValue
from application.ports.media import ReleaseIndex, TitleCatalog
from application.ports.messenger import Messenger
from application.ports.searches import SearchUnitOfWork
from domain.releases.chain_profile import ChainConfig
from domain.viewing.advisor import AdvisorConfig


class RunSearch:
    def __init__(
        self,
        *,
        uow: Callable[[], SearchUnitOfWork],
        index: ReleaseIndex,
        catalog: TitleCatalog,
        messenger: Messenger,
        clock: Clock,
        chain: ChainConfig,
        advisor: AdvisorConfig,
        space_bytes: int,
    ) -> None:
        self._uow = uow
        self._index = index
        self._catalog = catalog
        self._messenger = messenger
        self._clock = clock
        self._chain = chain
        self._advisor = advisor
        self._space_bytes = space_bytes

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        return None
