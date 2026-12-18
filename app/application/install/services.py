"""Юніти systemd і налаштування, які ставить `slate install`."""

from typing import Literal

from application.ports.host import Host

ChatChannel = Literal["notificator", "telegram"]

SERVICE_USER = "slate"
ENV_FILE = "/etc/slate/slate.env"
UNIT_DIR = "/etc/systemd/system"


def render_units() -> dict[str, str]:
    """Ім'я файлу юніта → його текст."""
    raise NotImplementedError


def units_to_enable(channel: ChatChannel) -> tuple[str, ...]:
    raise NotImplementedError


def render_env(channel: ChatChannel) -> str:
    raise NotImplementedError


class InstallServices:
    def __init__(self, host: Host) -> None:
        self._host = host

    def execute(self, channel: ChatChannel | None = None) -> ChatChannel:
        """Повертає канал, для якого поставлено сервіси."""
        raise NotImplementedError
