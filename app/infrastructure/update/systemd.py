"""Сервіси slate після оновлення: міграції й перезапуск через systemd."""

import subprocess

from application.install.services import API, MIGRATE, TELEGRAM, WORKER
from application.ports.updates import MigrationFailed, RestartFailed


def _systemctl(*arguments: str) -> None:
    subprocess.run(["systemctl", *arguments], check=True)  # noqa: S603, S607 — команда складена тут


class SystemdServices:
    def migrate(self) -> None:
        """`slate-migrate` — разовий юніт: перезапуск ганяє міграції й початкових користувачів наново."""
        try:
            _systemctl("restart", MIGRATE)
        except subprocess.CalledProcessError as error:
            raise MigrationFailed from error

    def restart(self) -> None:
        # try-restart не вмикає й не запускає те, що не працювало (наприклад, telegram за каналу notificator).
        try:
            _systemctl("try-restart", API, WORKER, TELEGRAM)
        except subprocess.CalledProcessError as error:
            raise RestartFailed from error
