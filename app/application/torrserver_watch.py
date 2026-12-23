"""Перезапуск завислого TorrServer: висока завантаженість процесора без жодної активної роздачі."""

from collections.abc import Callable

from application.ports.clock import Clock
from application.ports.torrserver_watch import (
    ActiveTorrents,
    TorrServerProcess,
    WatchState,
)


class WatchTorrServer:
    def __init__(
        self,
        process: TorrServerProcess,
        torrents: ActiveTorrents,
        state: WatchState,
        clock: Clock,
        say: Callable[[str], None],
    ) -> None:
        raise NotImplementedError

    def execute(self) -> None:
        """Один тік таймера: порівнює з попереднім знімком і за потреби перезапускає TorrServer."""
        raise NotImplementedError
