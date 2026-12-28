"""Стежити за активною роздачею сезону чи припинити: стеження одне на сезон, вимкнене лишає дані для повторного вмикання."""

from collections.abc import Callable
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.series import SeriesUnitOfWork


@dataclass(frozen=True, kw_only=True)
class FollowSeries:
    uow: Callable[[], SeriesUnitOfWork]
    clock: Clock

    async def enable(self, info_hash: str) -> None:
        """`NotFound` — активної роздачі нема; відмова (`WatchRefused`) каже причину."""
        raise NotImplementedError

    async def disable(self, info_hash: str) -> None:
        """`NotFound` — за цією роздачею не стежимо."""
        raise NotImplementedError
