"""Фейк завантаження постерів для BDD: віддає задане й запамʼятовує звернення (мережі нема)."""

from application.ports.posters import PosterUnavailable


class FakePosters:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.down = False

    async def fetch(self, url: str) -> bytes:
        self.calls.append(url)
        if self.down:
            raise PosterUnavailable("TMDB не відповідає")
        return f"image:{url}".encode()
