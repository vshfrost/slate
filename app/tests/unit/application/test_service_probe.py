"""Проба сервісу кабінету: відповів, не прийняв ключ чи мовчить — без адрес і ключів у тексті."""

import io
import urllib.error
import urllib.request
from collections.abc import Callable
from email.message import Message
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal

from application.ports.account import Reach
from infrastructure.account.probe import HttpServiceProbe

URL = "http://127.0.0.1:8096"


class _Reply(io.BytesIO):
    def __enter__(self) -> _Reply:
        return self

    def __exit__(self, *_: object) -> None:
        return None


def _http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(URL, code, "x", Message(), io.BytesIO(b""))


def _serve(
    monkeypatch: pytest.MonkeyPatch, answer: Callable[[Any], bytes | Exception]
) -> list[Any]:
    seen: list[Any] = []

    def urlopen(request: Any, timeout: float | None = None) -> _Reply:
        seen.append(request)
        result = answer(request)
        if isinstance(result, Exception):
            raise result
        return _Reply(result)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return seen


def _probe(**extra: Any) -> HttpServiceProbe:
    return HttpServiceProbe(app="jellyfin", url=URL, path="/System/Info", **extra)


def test_answer_means_service_works(
    portal: BlockingPortal, monkeypatch: pytest.MonkeyPatch
) -> None:
    _serve(monkeypatch, lambda _: b"{}")
    assert portal.call(_probe().reach) is Reach.OK


@pytest.mark.parametrize("code", [401, 403])
def test_rejected_key_means_login_needed(
    portal: BlockingPortal, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    _serve(monkeypatch, lambda _: _http_error(code))
    assert portal.call(_probe().reach) is Reach.LOGIN


@pytest.mark.parametrize("failure", [_http_error(500), OSError("refused")])
def test_server_error_or_silence_means_down(
    portal: BlockingPortal, monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    _serve(monkeypatch, lambda _: failure)
    assert portal.call(_probe().reach) is Reach.DOWN


def test_key_goes_in_header_to_given_path(
    portal: BlockingPortal, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _serve(monkeypatch, lambda _: b"{}")
    portal.call(_probe(headers={"X-Emby-Token": "KEY"}).reach)
    assert seen[0].full_url == f"{URL}/System/Info"
    assert seen[0].get_header("X-emby-token") == "KEY"


def test_qbittorrent_refused_login_means_login_needed(
    portal: BlockingPortal, monkeypatch: pytest.MonkeyPatch
) -> None:
    _serve(monkeypatch, lambda _: b"Fails.")
    probe = HttpServiceProbe(app="qbittorrent", url=URL, login=("admin", "wrong"))
    assert portal.call(probe.reach) is Reach.LOGIN


def test_qbittorrent_accepted_login_means_works(
    portal: BlockingPortal, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _serve(monkeypatch, lambda _: b"Ok.")
    probe = HttpServiceProbe(app="qbittorrent", url=URL, login=("admin", "right"))
    assert portal.call(probe.reach) is Reach.OK
    assert seen[0].full_url == f"{URL}/api/v2/auth/login"
