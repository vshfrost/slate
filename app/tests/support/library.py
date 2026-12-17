"""Фейковий Jellyfin для BDD."""

from application.ports.library import MediaServerUnavailable


class FakeMediaServer:
    def __init__(self) -> None:
        self.refreshes = 0
        self.down = False
        self.playing: set[str] = set()  # імена файлів, які зараз дивляться

    async def refresh(self) -> None:
        if self.down:
            raise MediaServerUnavailable("Jellyfin не відповідає")
        self.refreshes += 1

    async def is_playing(self, filename: str) -> bool:
        if self.down:
            raise MediaServerUnavailable("Jellyfin не відповідає")
        return filename in self.playing
