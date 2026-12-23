"""Prowlarr на борді: відкрити доступ, тримати й закрити його, переслати запит браузера в Prowlarr."""

from collections.abc import Sequence

from application.ports.prowlarr_board import ProwlarrWeb, WebResponse
from application.prowlarr_board.access import BoardAccess


class ProwlarrBoardError(Exception):
    """Prowlarr з борди недоступний; `text` показують людині, `code` — для API."""

    def __init__(self, code: str, text: str) -> None:
        super().__init__(text)
        self.code = code
        self.text = text


class ProwlarrLogin:
    def __init__(self, user: str, password: str) -> None:
        self.user = user
        self.password = password


class ProwlarrBoard:
    def __init__(
        self,
        access: BoardAccess,
        web: ProwlarrWeb,
        *,
        login: ProwlarrLogin,
        proxy_port: int | None,
    ) -> None:
        self._access = access
        self._web = web
        self._login = login
        self._proxy_port = proxy_port

    @property
    def proxy_port(self) -> int | None:
        raise NotImplementedError

    @property
    def connected(self) -> bool:
        """Є порт проксі й логін, яким slate входить у Prowlarr."""
        raise NotImplementedError

    def open(self) -> str:
        """Перевіряє Prowlarr і дає браузеру ключ доступу."""
        raise NotImplementedError

    def keep(self, token: str) -> bool:
        raise NotImplementedError

    def close(self, token: str) -> None:
        raise NotImplementedError

    def allows(self, token: str | None) -> bool:
        raise NotImplementedError

    def forward(
        self, method: str, target: str, headers: Sequence[tuple[str, str]], body: bytes
    ) -> WebResponse:
        raise NotImplementedError
