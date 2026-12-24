"""Чи відповідає апка, з якою працює slate."""

import http.client
import urllib.error
import urllib.request

_TIMEOUT = 2.0  # менше за час, який `/metrics` дає на кожне джерело
_SERVER_ERROR = 500


class HttpDependency:
    def __init__(self, *, app: str, url: str) -> None:
        self.app = app
        self._url = url

    def up(self) -> bool:
        """Будь-яка HTTP-відповідь, окрім помилки сервера (навіть 401 чи 403), — апка живе."""
        try:
            with urllib.request.urlopen(self._url, timeout=_TIMEOUT):  # noqa: S310 — адреса з налаштувань
                return True
        except urllib.error.HTTPError as error:
            return error.code < _SERVER_ERROR
        except OSError, http.client.HTTPException:
            return False
