"""Фейкові проби сервісів кабінету: стан задається тестом, решта сервісів за замовчуванням працює."""

from application.ports.account import Reach


class FakeServices:
    def __init__(self) -> None:
        self.state: dict[str, Reach | Exception] = {}

    def probe(self, *, app: str, **_: object) -> FakeProbe:
        return FakeProbe(self, app)


class FakeProbe:
    def __init__(self, services: FakeServices, app: str) -> None:
        self.app = app
        self._services = services

    async def reach(self) -> Reach:
        state = self._services.state.get(self.app, Reach.OK)
        if isinstance(state, Exception):
            raise state
        return state
