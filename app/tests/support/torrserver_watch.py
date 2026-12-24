"""Фейки для перевірки завислого TorrServer: процес, список роздач і збережений відлік."""

from datetime import datetime

from application.ports.metrics import WatchFacts
from application.ports.torrents import TorrentsUnavailable
from application.ports.torrserver_watch import ProcessState, Sample


class FakeTorrServer:
    """Служба torrserver.service і її HTTP-список роздач."""

    def __init__(self) -> None:
        self.running = True
        self.pid = 100
        self.cpu_seconds = 0.0
        self.active = 0
        self.list_down = False
        # Роздачі в базі TorrServer: переживають перезапуск, як файл бази на диску.
        self.saved = {"aaa111"}
        self.restarts = 0
        self.starts = 0
        # Активна роздача з'являється, коли список просять удруге за один тік (перед самим перезапуском).
        self.joins_on_recheck = False
        self.checks_in_tick = 0

    def state(self) -> ProcessState | None:
        if not self.running:
            return None
        return ProcessState(pid=self.pid, cpu_seconds=self.cpu_seconds)

    def restart(self) -> None:
        if not self.running:
            self.starts += 1  # `restart` запустив би зупинену службу
            self.running = True
        self.restarts += 1
        self.pid += 1
        self.cpu_seconds = 0.0
        self.active = 0

    def count(self) -> int:
        self.checks_in_tick += 1
        if self.list_down:
            raise TorrentsUnavailable("TorrServer не відповідає")
        if self.joins_on_recheck and self.checks_in_tick >= 2:
            return 1
        return self.active


class FakeWatchState:
    def __init__(self) -> None:
        self.sample: Sample | None = None

    def load(self) -> Sample | None:
        return self.sample

    def save(self, sample: Sample | None) -> None:
        self.sample = sample


class FakeWatchRecord:
    """Те, що перевірка записує для /metrics."""

    def __init__(self) -> None:
        self.hangs: list[datetime] = []
        self.runs: list[datetime] = []

    def read(self) -> WatchFacts:
        return WatchFacts(
            hangs=len(self.hangs),
            last_hang_at=self.hangs[-1] if self.hangs else None,
            last_run_at=self.runs[-1] if self.runs else None,
        )

    def hung(self, at: datetime) -> None:
        self.hangs.append(at)

    def checked(self, at: datetime) -> None:
        self.runs.append(at)
