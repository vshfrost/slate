"""Веб-інтерфейс qBittorrent через `http.client`: вхід за формою й запити браузера без переходів за `Location`."""

import http.client
import logging
from collections.abc import Sequence
from urllib.parse import urlencode, urlsplit

from application.ports.prowlarr_board import WebResponse
from application.ports.qbittorrent_board import (
    QBittorrentLoginRefused,
    QBittorrentWebUnavailable,
)
from infrastructure.media.prowlarr_web import HOP_BY_HOP, has_header, read_chunks

logger = logging.getLogger(__name__)

_COOKIE = "SID"


class QBittorrentWebSession:
    def __init__(self, *, base_url: str, timeout: float) -> None:
        parts = urlsplit(base_url)
        self._host = parts.hostname or "127.0.0.1"
        self._port = parts.port or 80
        self._timeout = timeout

    def login(self, user: str, password: str) -> str:
        """`POST /api/v2/auth/login`: відповідь `Ok.` із `Set-Cookie: SID=…`; хибний пароль — `Fails.` без кукі."""
        form = urlencode({"username": user, "password": password})
        response = self._request(
            "POST",
            "/api/v2/auth/login",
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
        raise QBittorrentLoginRefused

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
            # Host лишається таким, яким його надіслав браузер, а Origin і Referer — його ж: qBittorrent звіряє їх між собою.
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
            logger.warning("qBittorrent не відповів на запит з борди")
            raise QBittorrentWebUnavailable from None
