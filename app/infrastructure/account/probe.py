"""Проба сервісу для кабінету: відповідає, не приймає ключ чи мовчить."""

from collections.abc import Mapping

from application.ports.account import Reach


class HttpServiceProbe:
    def __init__(
        self,
        *,
        app: str,
        url: str,
        path: str = "",
        headers: Mapping[str, str] | None = None,
        login: tuple[str, str] | None = None,
    ) -> None:
        raise NotImplementedError

    async def reach(self) -> Reach:
        raise NotImplementedError
