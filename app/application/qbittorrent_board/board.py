"""qBittorrent на борді: відкрити доступ, тримати й закрити його, переслати дозволений запит браузера в qBittorrent."""

from collections.abc import Sequence
from dataclasses import dataclass

from application.ports.prowlarr_board import WebResponse
from application.ports.qbittorrent_board import (
    QBittorrentLoginRefused,
    QBittorrentWeb,
    QBittorrentWebUnavailable,
)
from application.prowlarr_board.access import BoardAccess

COMMAND = "slate setup qbittorrent"
NOT_CONNECTED = (
    "qBittorrent з борди не налаштований: slate не знає його пароля. "
    f"На сервері виконайте команду {COMMAND}."
)
LOGIN_REFUSED = (
    "qBittorrent не прийняв логін і пароль, які знає slate (їх могли змінити). "
    f"На сервері виконайте команду {COMMAND}."
)
UNAVAILABLE = (
    "qBittorrent не відповідає. На сервері перевірте службу: systemctl status qbittorrent-nox. "
    "Скачування, які slate веде сам, від цього не зупиняються."
)
# qBittorrent без чинної сесії відповідає `403`, а не переходом на сторінку входу.
_SESSION_LOST = 403
# Те, що браузер шле сам: вхід у qBittorrent робить slate, а чужа кукі чи Authorization лише заважають.
_NOT_FORWARDED = frozenset({"cookie", "authorization"})


class QBittorrentBoardError(Exception):
    """qBittorrent з борди недоступний; `text` показують людині, `code` — для API."""

    def __init__(self, code: str, text: str) -> None:
        super().__init__(text)
        self.code = code
        self.text = text


@dataclass(frozen=True, slots=True)
class QBittorrentLogin:
    user: str
    password: str


class QBittorrentBoard:
    def __init__(
        self,
        access: BoardAccess,
        web: QBittorrentWeb,
        *,
        login: QBittorrentLogin,
        proxy_port: int | None,
    ) -> None:
        self._access = access
        self._web = web
        self._login = login
        self._proxy_port = proxy_port
        # Кукі входу slate в qBittorrent: одна на всіх, лише в пам'яті. Два одночасні входи нешкідливі: чинний останній.
        self._session: str | None = None

    @property
    def proxy_port(self) -> int | None:
        return self._proxy_port

    @property
    def connected(self) -> bool:
        """Є порт проксі й пароль, яким slate входить у qBittorrent."""
        return (
            self._proxy_port is not None
            and bool(self._login.user)
            and bool(self._login.password)
        )

    def open(self) -> str:
        """Перевіряє qBittorrent і дає браузеру ключ доступу."""
        if not self.connected:
            raise QBittorrentBoardError("qbittorrent_not_connected", NOT_CONNECTED)
        # Вхід щоразу заново: це й перевірка, що qBittorrent живий і пускає slate.
        self._sign_in(replace=self._session)
        return self._access.grant()

    def keep(self, token: str) -> bool:
        return self._access.keep(token)

    def close(self, token: str) -> None:
        self._access.revoke(token)

    def allows(self, token: str | None) -> bool:
        return self._access.allows(token)

    def forward(
        self, method: str, target: str, headers: Sequence[tuple[str, str]], body: bytes
    ) -> WebResponse:
        """Запит браузера до qBittorrent із кукі входу slate; доступ і дозвільний перелік уже перевірено."""
        sent = [
            (name, value)
            for name, value in headers
            if name.lower() not in _NOT_FORWARDED
        ]
        session = self._sign_in(replace=None)
        response = self._send(method, target, sent, body, session)
        if response.status == _SESSION_LOST:
            # Сесія прострочилась: входимо знову й повторюємо запит один раз.
            response.close()
            session = self._sign_in(replace=session)
            response = self._send(method, target, sent, body, session)
        return response

    def _send(
        self,
        method: str,
        target: str,
        headers: Sequence[tuple[str, str]],
        body: bytes,
        session: str,
    ) -> WebResponse:
        try:
            return self._web.send(
                method, target, [*headers, ("Cookie", f"SID={session}")], body
            )
        except QBittorrentWebUnavailable:
            raise QBittorrentBoardError(
                "qbittorrent_unavailable", UNAVAILABLE
            ) from None

    def _sign_in(self, *, replace: str | None) -> str:
        """Чинна кукі входу; нову беремо, лише якщо її нема чи вона та, що вже не діє (`replace`)."""
        if self._session is not None and self._session != replace:
            return self._session
        try:
            self._session = self._web.login(self._login.user, self._login.password)
        except QBittorrentLoginRefused:
            self._session = None
            raise QBittorrentBoardError(
                "qbittorrent_login_refused", LOGIN_REFUSED
            ) from None
        except QBittorrentWebUnavailable:
            raise QBittorrentBoardError(
                "qbittorrent_unavailable", UNAVAILABLE
            ) from None
        return self._session
