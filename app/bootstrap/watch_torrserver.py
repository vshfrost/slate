"""`python -m bootstrap.watch_torrserver`: перезапускає завислий TorrServer (юніт `slate-torrserver-watch.timer`, від root)."""

import subprocess
import sys

from application.torrserver_watch import WatchTorrServer
from infrastructure.clock import SystemClock
from infrastructure.metrics.watch_record import JsonWatchRecord
from infrastructure.setup.torrserver_watch import (
    HttpActiveTorrents,
    JsonWatchState,
    SystemdTorrServer,
)


def _say(text: str) -> None:
    print(text, flush=True)  # noqa: T201 — потрапляє в журнал journald


def main() -> int:
    try:
        WatchTorrServer(
            SystemdTorrServer(),
            HttpActiveTorrents(),
            JsonWatchState(),
            SystemClock(),
            _say,
            JsonWatchRecord(),
        ).execute()
    except (subprocess.CalledProcessError, OSError) as error:
        print(f"Помилка: перевірка TorrServer не вдалася: {error}", file=sys.stderr)  # noqa: T201 — журнал journald
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
