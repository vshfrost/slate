"""Перезапуск завислого TorrServer: висока завантаженість процесора без жодної активної роздачі."""

from collections.abc import Callable
from datetime import timedelta

from application.install.service_units import TORRSERVER
from application.ports.clock import Clock
from application.ports.metrics import WatchRecord
from application.ports.torrents import TorrentsUnavailable
from application.ports.torrserver_watch import (
    ActiveTorrents,
    Sample,
    TorrServerProcess,
    WatchState,
)

BUSY_CORES = 0.5
BUSY_FOR = timedelta(minutes=5)


class WatchTorrServer:
    def __init__(  # noqa: PLR0913, PLR0917 — порти однієї перевірки
        self,
        process: TorrServerProcess,
        torrents: ActiveTorrents,
        state: WatchState,
        clock: Clock,
        say: Callable[[str], None],
        record: WatchRecord,
    ) -> None:
        self._process = process
        self._torrents = torrents
        self._state = state
        self._clock = clock
        self._say = say
        self._record = record

    def execute(self) -> None:
        """Один тік таймера; що перевірка завершилася, записується для `/metrics` (збій — без запису)."""
        self._check()
        self._record.checked(self._clock.now())

    def _check(self) -> None:
        """Порівнює з попереднім знімком і за потреби перезапускає TorrServer.

        Перезапуск лише коли весь час від `busy_since` навантаження було не менше `BUSY_CORES`,
        а список роздач відповідав і активних у ньому не було. Будь-що інше — відлік спочатку.
        """
        now = self._clock.now()
        current = self._process.state()
        previous = self._state.load()
        if current is None:  # зупинено вручну: не чіпаємо й не запускаємо
            self._state.save(None)
            return
        fresh = Sample(at=now, pid=current.pid, cpu_seconds=current.cpu_seconds)
        if (
            previous is None
            or previous.pid != current.pid
            or current.cpu_seconds < previous.cpu_seconds
            or now <= previous.at
        ):
            self._state.save(fresh)
            return
        elapsed = (now - previous.at).total_seconds()
        if (current.cpu_seconds - previous.cpu_seconds) / elapsed < BUSY_CORES:
            self._state.save(fresh)
            return
        if not self._nobody_watching():
            self._state.save(fresh)
            return
        since = previous.busy_since or previous.at
        busy_cpu = previous.busy_cpu if previous.busy_since else previous.cpu_seconds
        busy = Sample(
            at=now,
            pid=current.pid,
            cpu_seconds=current.cpu_seconds,
            busy_since=since,
            busy_cpu=busy_cpu,
        )
        lasted = now - since
        if lasted < BUSY_FOR:
            self._state.save(busy)
        elif not self._nobody_watching():  # роздача ожила перед самим перезапуском
            self._state.save(fresh)
        else:
            cores = (current.cpu_seconds - busy_cpu) / lasted.total_seconds()
            self._say(
                f"TorrServer завис: {cores:.1f} ядра процесора {_duration(lasted)} поспіль, "
                f"активних роздач нема; перезапускаю {TORRSERVER}"
            )
            self._process.restart()
            self._record.hung(now)
            self._state.save(None)

    def _nobody_watching(self) -> bool:
        """`False` і коли активна роздача є, і коли список не віддали: невідомо, чи хтось дивиться."""
        try:
            return self._torrents.count() == 0
        except TorrentsUnavailable:
            return False


def _duration(span: timedelta) -> str:
    minutes, seconds = divmod(int(span.total_seconds()), 60)
    return f"{minutes} хв {seconds} с"
