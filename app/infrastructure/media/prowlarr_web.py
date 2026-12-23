"""Веб-інтерфейс Prowlarr через `http.client`: вхід за формою й запити браузера без переходів за `Location`."""

import http.client
import logging
from collections.abc import Iterator, Sequence
from urllib.parse import urlencode, urlsplit

from application.ports.prowlarr_board import (
    ProwlarrLoginRefused,
    ProwlarrWebUnavailable,
    WebResponse,
)

logger = logging.getLogger(__name__)

_COOKIE = "ProwlarrAuth"
_CHUNK = 64 * 1024
# Це з'єднання рахується окремо для кожного запиту, тож такі заголовки браузера Prowlarr не потрібні.
HOP_BY_HOP = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-connection",
        "transfer-encoding",
        "upgrade",
        "te",
        "content-length",
    }
)


class ProwlarrWebSession:
    def __init__(self, *, base_url: str, timeout: float) -> None:
        parts = urlsplit(base_url)
        self._host = parts.hostname or "127.0.0.1"
        self._port = parts.port or 80
        self._timeout = timeout

    def login(self, user: str, password: str) -> str:
        """Вхід за формою, як у браузері; відповідь `302` ставить кукі `ProwlarrAuth`."""
        form = urlencode({"username": user, "password": password, "rememberMe": "on"})
        response = self._request(
            "POST",
            "/login",
            [("Content-Type", "application/x-www-form-urlencoded")],
            form.encode(),
        )
        try:
            for name, value in response.getheaders():
                if name.lower() == "set-cookie" and value.startswith(f"{_COOKIE}="):
                    return value.partition(";")[0].partition("=")[2]
        finally:
            response.read()
            response.close()
        # Хибний логін Prowlarr показує знову сторінку входу, без кукі; сторінка нічого не каже про причину.
        raise ProwlarrLoginRefused

    def send(
        self,
        method: str,
        target: str,
        headers: Sequence[tuple[str, str]],
        body: bytes,
    ) -> WebResponse:
        sent = [(n, v) for n, v in headers if n.lower() not in HOP_BY_HOP]
        response = self._request(method, target, sent, body)
        return WebResponse(
            status=response.status,
            headers=[(n, v) for n, v in response.getheaders()],
            body=read_chunks(response),
            close=response.close,
        )

    def _request(
        self,
        method: str,
        target: str,
        headers: Sequence[tuple[str, str]],
        body: bytes,
    ) -> http.client.HTTPResponse:
        connection = http.client.HTTPConnection(
            self._host, self._port, timeout=self._timeout
        )
        try:
            # Host лишається таким, яким його надіслав браузер: сторінки Prowlarr самі будують адреси за ним.
            connection.putrequest(
                method,
                target,
                skip_host=has_header(headers, "host"),
                skip_accept_encoding=has_header(headers, "accept-encoding"),
            )
            for name, value in headers:
                connection.putheader(name, value)
            if body or method in {"POST", "PUT", "PATCH"}:
                connection.putheader("Content-Length", str(len(body)))
            connection.endheaders(body or None)
            return connection.getresponse()
        except OSError, http.client.HTTPException:
            connection.close()
            # Причину в журнал не пишемо: у ній може бути адреса із ключем.
            logger.warning("Prowlarr не відповів на запит з борди")
            raise ProwlarrWebUnavailable from None


def has_header(headers: Sequence[tuple[str, str]], name: str) -> bool:
    return any(header.lower() == name for header, _ in headers)


def read_chunks(response: http.client.HTTPResponse) -> Iterator[bytes]:
    try:
        while chunk := response.read1(_CHUNK):
            yield chunk
    finally:
        response.close()
