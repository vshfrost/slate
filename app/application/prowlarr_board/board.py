"""Prowlarr на борді: відкрити доступ, тримати й закрити його, переслати запит браузера в Prowlarr."""

from collections.abc import Sequence
from dataclasses import dataclass

from application.ports.prowlarr_board import (
    ProwlarrLoginRefused,
    ProwlarrWeb,
    ProwlarrWebUnavailable,
    WebResponse,
)
from application.prowlarr_board.access import BoardAccess

COMMAND = "slate prowlarr"
NOT_CONNECTED = (
    "Prowlarr з борди не налаштований: slate не знає його логіна. "
    f"На сервері виконайте команду {COMMAND}: вона покаже адресу, логін і пароль Prowlarr."
)
LOGIN_REFUSED = (
    "Prowlarr не прийняв логін, який slate знає (його могли змінити). "
    f"Відкрийте Prowlarr за адресою з команди {COMMAND} на сервері."
)
UNAVAILABLE = (
    "Prowlarr не відповідає. На сервері перевірте службу: systemctl status prowlarr. "
    "Пошук у slate від цього не зупиняється."
)
_LOGIN_PAGE = "/login"
_REDIRECTS = frozenset({301, 302, 303, 307, 308})
# Те, що браузер шле сам: вхід у Prowlarr робить slate, а чужа кукі чи Authorization лише заважають.
_NOT_FORWARDED = frozenset({"cookie", "authorization"})


class ProwlarrBoardError(Exception):
    """Prowlarr з борди недоступний; `text` показують людині, `code` — для API."""

    def __init__(self, code: str, text: str) -> None:
        super().__init__(text)
        self.code = code
        self.text = text


@dataclass(frozen=True, slots=True)
class ProwlarrLogin:
    user: str
    password: str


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
        # Кукі входу slate в Prowlarr: одна на всіх, лише в пам'яті. Два одночасні входи нешкідливі: чинний останній.
        self._session: str | None = None

    @property
    def proxy_port(self) -> int | None:
        return self._proxy_port

    @property
    def connected(self) -> bool:
        """Є порт проксі й логін, яким slate входить у Prowlarr."""
        return (
            self._proxy_port is not None
            and bool(self._login.user)
            and bool(self._login.password)
        )

    def open(self) -> str:
        """Перевіряє Prowlarr і дає браузеру ключ доступу."""
        if not self.connected:
            raise ProwlarrBoardError("prowlarr_not_connected", NOT_CONNECTED)
        # Вхід щоразу заново: це й перевірка, що Prowlarr живий і пускає slate.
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
        """Запит браузера до Prowlarr із кукі входу slate; доступ уже перевірено."""
        sent = [
            (name, value)
            for name, value in headers
            if name.lower() not in _NOT_FORWARDED
        ]
        session = self._sign_in(replace=None)
        response = self._send(method, target, sent, body, session)
        if self._asks_to_sign_in(response, target):
            # Кукі прострочилась: входимо знову й повторюємо запит один раз.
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
                method, target, [*headers, ("Cookie", f"ProwlarrAuth={session}")], body
            )
        except ProwlarrWebUnavailable:
            raise ProwlarrBoardError("prowlarr_unavailable", UNAVAILABLE) from None

    @staticmethod
    def _asks_to_sign_in(response: WebResponse, target: str) -> bool:
        if response.status not in _REDIRECTS or target.startswith(_LOGIN_PAGE):
            return False
        location = next(
            (value for name, value in response.headers if name.lower() == "location"),
            "",
        )
        return location.partition("?")[0].rstrip("/").endswith(_LOGIN_PAGE)

    def _sign_in(self, *, replace: str | None) -> str:
        """Чинна кукі входу; нову беремо, лише якщо її нема чи вона та, що вже не діє (`replace`)."""
        if self._session is not None and self._session != replace:
            return self._session
        try:
            self._session = self._web.login(self._login.user, self._login.password)
        except ProwlarrLoginRefused:
            self._session = None
            raise ProwlarrBoardError("prowlarr_login_refused", LOGIN_REFUSED) from None
        except ProwlarrWebUnavailable:
            raise ProwlarrBoardError("prowlarr_unavailable", UNAVAILABLE) from None
        return self._session
