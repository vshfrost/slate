"""Фейковий веб-інтерфейс Prowlarr для борди: вхід за формою й запити браузера, без мережі."""

from collections.abc import Sequence
from dataclasses import dataclass

from application.ports.prowlarr_board import (
    ProwlarrLoginRefused,
    ProwlarrWebUnavailable,
    WebResponse,
)

LOGIN_PAGE = "/login"


@dataclass(frozen=True, slots=True)
class Seen:
    method: str
    target: str
    headers: dict[str, str]
    body: bytes


class FakeProwlarrWeb:
    """Prowlarr із входом за формою: без чинної кукі `ProwlarrAuth` відповідає `302 → /login`."""

    def __init__(self, user: str, password: str) -> None:
        self.credentials = (user, password)
        self.down = False
        self.logins = 0
        self.sessions: set[str] = set()
        self.seen: list[Seen] = []
        # (метод, шлях) → (статус, тіло); решта — сторінка Prowlarr.
        self.answers: dict[tuple[str, str], tuple[int, bytes]] = {}
        self.cookie_pushed = "ProwlarrAuth=pushed-by-prowlarr; Path=/; HttpOnly"

    def expire_sessions(self) -> None:
        self.sessions.clear()

    def login(self, user: str, password: str) -> str:
        if self.down:
            raise ProwlarrWebUnavailable("Prowlarr не відповідає")
        if (user, password) != self.credentials:
            raise ProwlarrLoginRefused("Prowlarr не прийняв логін")
        self.logins += 1
        session = f"session-{self.logins}"
        self.sessions.add(session)
        return session

    def send(
        self,
        method: str,
        target: str,
        headers: Sequence[tuple[str, str]],
        body: bytes,
    ) -> WebResponse:
        if self.down:
            raise ProwlarrWebUnavailable("Prowlarr не відповідає")
        sent = {name.lower(): value for name, value in headers}
        self.seen.append(Seen(method, target, sent, body))
        cookie = sent.get("cookie", "")
        if not any(f"ProwlarrAuth={session}" in cookie for session in self.sessions):
            return WebResponse(302, [("Location", LOGIN_PAGE)], iter(()))
        path = target.partition("?")[0]
        status, content = self.answers.get(
            (method, path), (200, b"<html><title>Prowlarr</title></html>")
        )
        return WebResponse(
            status,
            [("Content-Type", "text/html"), ("Set-Cookie", self.cookie_pushed)],
            iter((content,)),
        )
