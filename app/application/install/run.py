"""`slate install`: кроки по черзі, прогрес, зупинка з поясненням."""

from collections.abc import Callable, Mapping

from application.install.artifacts import PINNED, Artifact
from application.install.services import ChatChannel
from application.ports.host import Host


class InstallError(Exception):
    """Установлення зупинено; текст — для людини: що сталося й як повторити."""


class InstallAll:
    def __init__(
        self,
        host: Host,
        report: Callable[[str], None],
        new_password: Callable[[], str],
        artifacts: Mapping[str, Artifact] = PINNED,
    ) -> None:
        self._host = host
        self._report = report
        self._new_password = new_password
        self._artifacts = artifacts

    def execute(self, channel: ChatChannel | None = None) -> None:
        raise NotImplementedError
