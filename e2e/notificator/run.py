"""Запуск справжнього notificator для E2E slate.

Код сервісу — той самий, що в проді. Підмінено лише дві речі, яких конфіг не дозволяє:
- адресу Telegram Bot API (у notificator вона зашита) — на фейковий Telegram зі змінної E2E_TELEGRAM_API;
- `listen`: notificator не слухає 0.0.0.0, тож у контейнері береться його власна адреса.
"""

import json
import os
import signal
import socket
import sys
import threading

sys.path.insert(0, "/opt/notificator")

from notificator.channels import REGISTRY, TelegramChannel  # noqa: E402
from notificator.config import load_config  # noqa: E402
from notificator.service import Service  # noqa: E402


class FakeApiTelegram(TelegramChannel):
    def __init__(self) -> None:
        super().__init__(api_base=os.environ["E2E_TELEGRAM_API"])


def main() -> int:
    with open("/etc/notificator/config.json", encoding="utf-8") as source:
        config = json.load(source)
    config["listen"] = "%s:8781" % socket.gethostbyname(socket.gethostname())
    with open("/tmp/notificator.json", "w", encoding="utf-8") as target:  # noqa: S108
        json.dump(config, target)
    os.environ["NOTIFICATOR_CONFIG"] = "/tmp/notificator.json"  # noqa: S108
    registry = dict(REGISTRY, telegram=FakeApiTelegram)
    service = Service(load_config(os.environ, registry), registry)
    service.start()
    stop = threading.Event()
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: stop.set())
    while not stop.wait(0.5):
        pass
    service.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
