"""Фейковий веб-інтерфейс qBittorrent для борди: вхід за формою й запити браузера, без мережі."""

from collections.abc import Sequence
from dataclasses import dataclass

from application.ports.prowlarr_board import WebResponse
from application.ports.qbittorrent_board import (
    QBittorrentLoginRefused,
    QBittorrentWebUnavailable,
)


@dataclass(frozen=True, slots=True)
class Seen:
    method: str
    target: str
    headers: dict[str, str]
    body: bytes


class FakeQBittorrentWeb:
    """qBittorrent із входом: без чинної кукі `SID` відповідає `403`, як справжній."""

    def __init__(self, user: str, password: str) -> None:
        self.credentials = (user, password)
        self.down = False
        self.logins = 0
        self.sessions: set[str] = set()
        self.seen: list[Seen] = []
        # (метод, шлях) → (статус, тіло); решта — сторінка qBittorrent.
        self.answers: dict[tuple[str, str], tuple[int, bytes]] = {}
        self.cookie_pushed = "SID=pushed-by-qbittorrent; Path=/; HttpOnly"

    def expire_sessions(self) -> None:
        self.sessions.clear()

    def login(self, user: str, password: str) -> str:
        if self.down:
            raise QBittorrentWebUnavailable("qBittorrent не відповідає")
        if (user, password) != self.credentials:
            raise QBittorrentLoginRefused("qBittorrent не прийняв логін")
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
            raise QBittorrentWebUnavailable("qBittorrent не відповідає")
        sent = {name.lower(): value for name, value in headers}
        self.seen.append(Seen(method, target, sent, body))
        cookie = sent.get("cookie", "")
        if not any(f"SID={session}" in cookie for session in self.sessions):
            return WebResponse(
                403, [("Content-Type", "text/plain")], iter((b"Forbidden",))
            )
        path = target.partition("?")[0]
        status, content = self.answers.get(
            (method, path), (200, b"<html><title>qBittorrent</title></html>")
        )
        return WebResponse(
            status,
            [("Content-Type", "text/html"), ("Set-Cookie", self.cookie_pushed)],
            iter((content,)),
        )
