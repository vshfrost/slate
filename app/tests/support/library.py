"""Фейковий Jellyfin для BDD."""

from application.ports.library import MediaServerUnavailable


class FakeMediaServer:
    def __init__(self) -> None:
        self.refreshes = 0
        self.down = False

    async def refresh(self) -> None:
        if self.down:
            raise MediaServerUnavailable("Jellyfin не відповідає")
        self.refreshes += 1
