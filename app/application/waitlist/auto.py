"""Автододавання з листа очікування: найкраща роздача, коли активної версії ще нема."""

from collections.abc import Callable
from dataclasses import dataclass

from application.one_version import OneVersionUnitOfWork
from application.ports.searches import SearchRecord
from application.ports.torrents import Downloads
from application.ports.waitlist import Auto, WaitEntry
from application.waitlist.choice import Pick
from application.waitlist.clicks import WaitClicks


@dataclass(frozen=True, kw_only=True)
class AutoAdd:
    viewing: Callable[[], OneVersionUnitOfWork]
    downloads: Downloads
    clicks: WaitClicks

    async def has_version(self, entry: WaitEntry) -> bool:
        """Чи є вже версія цього твору (для серіалу — цього сезону): стрім чи скачування, хоч би й скачується."""
        raise NotImplementedError

    async def start(
        self, entry: WaitEntry, record: SearchRecord, pick: Pick, *, others: int
    ) -> Auto:
        """Ставить стрім чи скачування вибраної роздачі; повторний виклик для тієї самої перевірки нічого не додає."""
        raise NotImplementedError
