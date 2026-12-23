"""Веб-інтерфейс Prowlarr через `http.client`: вхід за формою й запити браузера без переходів за `Location`."""

from collections.abc import Sequence

from application.ports.prowlarr_board import WebResponse


class ProwlarrWebSession:
    def __init__(self, *, base_url: str, timeout: float) -> None:
        self._base_url = base_url
        self._timeout = timeout

    def login(self, user: str, password: str) -> str:
        raise NotImplementedError

    def send(
        self,
        method: str,
        target: str,
        headers: Sequence[tuple[str, str]],
        body: bytes,
    ) -> WebResponse:
        raise NotImplementedError
