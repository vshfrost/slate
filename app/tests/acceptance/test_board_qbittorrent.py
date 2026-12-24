"""Кроки для features/board_qbittorrent.feature: кнопка в кабінеті, дозвіл і проксі qBittorrent; qBittorrent — фейк."""

import logging
import socket
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import timedelta
from http.cookies import SimpleCookie
from typing import Any

import pytest
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from bootstrap.api import create_app, qbittorrent_proxy_of
from bootstrap.settings import Settings
from tests.support.clock import FakeClock
from tests.support.messenger import FakeMessenger
from tests.support.qbittorrent_web import FakeQBittorrentWeb
from tests.support.torrents import FakeDownloads

scenarios("features/board_qbittorrent.feature")

PASSWORD = "QBIT-PASSWORD-SECRET"  # noqa: S105 (тестовий, не секрет)
SESSION = "session-1"  # кукі входу, яку фейк віддає slate
COOKIE = "slate_qbittorrent"
CLOSED = "Доступ до qBittorrent закрито"
PAGE = b"<title>qBittorrent</title>"
PROXY_HOST = "192.168.1.20:8093"


@dataclass
class World:
    board: TestClient
    proxy: TestClient
    clock: FakeClock
    qbittorrent: FakeQBittorrentWeb
    keys: dict[str, str] = field(default_factory=dict)
    response: Any = None
    cookie: SimpleCookie = field(default_factory=SimpleCookie)
    bodies: list[str] = field(default_factory=list)

    def remember(self, response: Any) -> Any:
        self.response = response
        self.bodies.append(response.text)
        return response

    def headers_of(self, who: str, **more: str) -> dict[str, str]:
        key = self.keys.get(who)
        headers = {"Host": PROXY_HOST, **more}
        if key is not None:
            headers["Cookie"] = f"{COOKIE}={key}"
        return headers

    def visit(
        self, who: str, method: str, path: str, *, body: str = "", **headers: str
    ) -> Any:
        self.board.cookies.clear()
        self.proxy.cookies.clear()
        return self.remember(
            self.proxy.request(
                method,
                path,
                content=body.encode(),
                headers=self.headers_of(who, **headers),
                follow_redirects=False,
            )
        )


@pytest.fixture
def config() -> dict[str, Any]:
    """Налаштування slate; кроки «Дано» доповнюють їх до того, як збереться застосунок."""
    return {
        "qbit_user": "slate",
        "qbit_password": SecretStr(PASSWORD),
        "qbit_proxy_port": 8093,
    }


@pytest.fixture
def qbittorrent() -> FakeQBittorrentWeb:
    return FakeQBittorrentWeb("slate", PASSWORD)


@pytest.fixture
def world(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    clock: FakeClock,
    config: dict[str, Any],
    qbittorrent: FakeQBittorrentWeb,
    caplog: pytest.LogCaptureFixture,
) -> Iterator[World]:
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr("bootstrap.container.SystemClock", lambda: clock)
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentWebSession",
        lambda **_: qbittorrent,
        raising=False,
    )
    monkeypatch.setattr(
        "bootstrap.container.QBittorrentDownloads", lambda **_: FakeDownloads()
    )
    monkeypatch.setattr(
        "bootstrap.container.build_messenger", lambda *_: FakeMessenger()
    )
    monkeypatch.setattr(socket, "gethostname", lambda: "slate-box")
    settings = Settings(
        environment="test",
        database_url=SecretStr(database_url),
        lan_ip="192.168.1.20",
        **config,
    )
    app = create_app(settings)
    with (
        TestClient(app, base_url="http://192.168.1.20:8000") as board,
        TestClient(qbittorrent_proxy_of(app), base_url=f"http://{PROXY_HOST}") as proxy,
    ):
        yield World(board, proxy, clock, qbittorrent)


# --- Дано ---


@given("slate знає пароль qBittorrent, а qBittorrent працює")
def known_login() -> None:
    """Типові налаштування й фейк уже такі."""


@given("qBittorrent не працює")
def qbittorrent_down(qbittorrent: FakeQBittorrentWeb) -> None:
    qbittorrent.down = True


@given("qBittorrent чекає інший пароль, ніж знає slate")
def other_password(qbittorrent: FakeQBittorrentWeb) -> None:
    qbittorrent.credentials = ("slate", "ІНШИЙ-ПАРОЛЬ")


@given("slate не знає пароля qBittorrent")
def no_login(config: dict[str, Any]) -> None:
    config["qbit_user"] = ""
    config["qbit_password"] = SecretStr("")


@given("порту проксі qBittorrent не задано")
def no_port(config: dict[str, Any]) -> None:
    config["qbit_proxy_port"] = None


# --- Коли ---


def _click(world: World, who: str, host: str = "192.168.1.20:8000") -> None:
    world.board.cookies.clear()
    response = world.remember(
        world.board.post(
            "/board/qbittorrent/access",
            headers={"Host": host, "Origin": f"http://{host}"},
        )
    )
    world.cookie = SimpleCookie()
    for header in response.headers.get_list("set-cookie"):
        world.cookie.load(header)
    if COOKIE in world.cookie and world.cookie[COOKIE].value:
        world.keys[who] = world.cookie[COOKIE].value


@when(parsers.parse('"{who}" натискає qBittorrent у кабінеті з адресою "{host}"'))
def click_with_host(world: World, who: str, host: str) -> None:
    _click(world, who, host)


@when(parsers.parse('"{who}" натискає qBittorrent у кабінеті'))
def click(world: World, who: str) -> None:
    _click(world, who)


@when(
    parsers.parse(
        '"{who}" відкриває на порту qBittorrent "{path}" з кукі "{cookie}" і заголовком Authorization "{auth}"'
    )
)
def visit_with_credentials(
    world: World, who: str, path: str, cookie: str, auth: str
) -> None:
    key = world.keys.get(who, "no-key")
    world.visit(
        who, "GET", path, Cookie=f"{COOKIE}={key}; {cookie}", Authorization=auth
    )


@when(
    parsers.re(
        r'"(?P<who>[^"]+)" відкриває на порту qBittorrent "(?P<path>[^"]+)" з кукі "(?P<cookie>[^"]+)"$'
    )
)
def visit_with_cookie(world: World, who: str, path: str, cookie: str) -> None:
    world.visit(who, "GET", path, Cookie=cookie)


@when(
    parsers.re(
        r'"(?P<who>[^"]+)" шле на порт qBittorrent "(?P<method>[A-Z]+)" "(?P<path>[^"]+)" з тілом "(?P<body>[^"]*)"$'
    )
)
def send_body(world: World, who: str, method: str, path: str, body: str) -> None:
    world.visit(who, method, path, body=body)


@when(
    parsers.parse('"{who}" відкриває на порту qBittorrent "{path}" за адресою "{host}"')
)
def visit_with_host(world: World, who: str, path: str, host: str) -> None:
    world.visit(who, "GET", path, Host=host)


@when(parsers.parse('"{who}" відкриває на порту qBittorrent "{path}"'))
def visit(world: World, who: str, path: str) -> None:
    world.visit(who, "GET", path)


@when(parsers.parse('хтось відкриває на порту qBittorrent "{path}" з ключем "{key}"'))
def visit_with_key(world: World, path: str, key: str) -> None:
    world.keys["хтось"] = key
    world.visit("хтось", "GET", path)


@when(parsers.parse('"{who}" просить на порту qBittorrent WebSocket "{path}"'))
def visit_websocket(world: World, who: str, path: str) -> None:
    world.visit(who, "GET", path, Connection="Upgrade", Upgrade="websocket")


@when(
    parsers.parse(
        '"{who}" шле на порт qBittorrent "{method}" "{path}" з чужого сайту "{origin}"'
    )
)
def visit_from_foreign_site(
    world: World, who: str, method: str, path: str, origin: str
) -> None:
    world.visit(who, method, path, Origin=origin)


@when(parsers.parse('qBittorrent на "{method} {path}" відповідає {status:d}'))
def qbittorrent_answers(
    world: World, qbittorrent: FakeQBittorrentWeb, method: str, path: str, status: int
) -> None:
    qbittorrent.answers[method, path] = (status, b"{}")


@when("сесія qBittorrent закінчилась")
def session_expired(qbittorrent: FakeQBittorrentWeb) -> None:
    qbittorrent.expire_sessions()


@when(parsers.parse('"{who}" закриває вкладку qBittorrent'))
def close_tab(world: World, who: str) -> None:
    world.board.cookies.clear()
    world.remember(
        world.board.delete(
            "/board/qbittorrent/access",
            headers={"Cookie": f"{COOKIE}={world.keys.get(who, 'no-key')}"},
        )
    )


def _signal(world: World, who: str) -> None:
    world.board.cookies.clear()
    world.remember(
        world.board.put(
            "/board/qbittorrent/access",
            headers={"Cookie": f"{COOKIE}={world.keys.get(who, 'no-key')}"},
        )
    )


@when(parsers.parse('борда "{who}" подає сигнал'))
def signal(world: World, who: str) -> None:
    _signal(world, who)


@when(parsers.parse('борда "{who}" подає сигнал щохвилини {times:d} разів'))
def signals(world: World, who: str, times: int) -> None:
    for _ in range(times):
        world.clock.advance(timedelta(minutes=1))
        _signal(world, who)


@when(parsers.parse("минає {minutes:d} хвилини {seconds:d} секунд"))
def time_passes_minutes_seconds(world: World, minutes: int, seconds: int) -> None:
    world.clock.advance(timedelta(minutes=minutes, seconds=seconds))


@when(parsers.parse("минає {minutes:d} хвилини"))
@when(parsers.parse("минає {minutes:d} хвилина"))
def time_passes_minutes(world: World, minutes: int) -> None:
    world.clock.advance(timedelta(minutes=minutes))


@when(parsers.parse("минає {seconds:d} секунда"))
def time_passes_seconds(world: World, seconds: int) -> None:
    world.clock.advance(timedelta(seconds=seconds))


@when("qBittorrent перестає працювати")
def goes_down(qbittorrent: FakeQBittorrentWeb) -> None:
    qbittorrent.down = True


@when("qBittorrent знову працює")
def comes_back(qbittorrent: FakeQBittorrentWeb) -> None:
    qbittorrent.down = False


@when("борда читає кабінет")
def read_account(world: World) -> None:
    world.board.cookies.clear()
    world.remember(world.board.get("/board/account"))


# --- Тоді ---


@then(parsers.parse("відповідь {status:d}"))
def status_is(world: World, status: int) -> None:
    assert world.response.status_code == status, world.response.text


@then(parsers.parse('відповідь {status:d} з текстом "{text}"'))
def status_with_text(world: World, status: int, text: str) -> None:
    assert world.response.status_code == status, world.response.text
    assert text in world.response.text


@then(parsers.parse("відповідь {status:d} зі сторінкою qBittorrent"))
def status_with_page(world: World, status: int) -> None:
    assert world.response.status_code == status, world.response.text
    assert PAGE in world.response.content


@then(parsers.parse('посилання на qBittorrent "{url}"'))
def link(world: World, url: str) -> None:
    assert world.response.json()["url"] == url


@then(parsers.parse('кукі доступу має HttpOnly, SameSite=Strict і шлях "{path}"'))
def cookie_flags(world: World, path: str) -> None:
    assert COOKIE in world.cookie, world.response.text
    morsel = world.cookie[COOKIE]
    assert morsel.value
    assert morsel["httponly"]
    assert str(morsel["samesite"]).lower() == "strict"
    assert morsel["path"] == path


@then("qBittorrent не отримав жодного запиту")
def nothing_sent(qbittorrent: FakeQBittorrentWeb) -> None:
    assert qbittorrent.seen == []


@then("qBittorrent отримав кукі входу, який slate взяв сам")
def got_login_cookie(qbittorrent: FakeQBittorrentWeb) -> None:
    assert qbittorrent.logins == 1
    assert qbittorrent.seen != []
    assert qbittorrent.seen[-1].headers["cookie"] == "SID=session-1"


@then("qBittorrent отримав лише кукі входу slate і не отримав Authorization")
def got_only_slate_cookie(qbittorrent: FakeQBittorrentWeb) -> None:
    assert qbittorrent.seen != []
    sent = qbittorrent.seen[-1].headers
    assert sent["cookie"] == "SID=session-1"
    assert "authorization" not in sent


@then("відповідь не ставить кукі")
def no_cookie_set(world: World) -> None:
    assert world.response.status_code == 200
    assert world.response.headers.get_list("set-cookie") == []


@when(
    parsers.re(
        r'"(?P<who>[^"]+)" шле на порт qBittorrent "(?P<method>[A-Z]+)" "(?P<path>[^"]+)" з тілом "(?P<body>.*)" і отримує (?P<status>\d+)'
    )
)
@then(
    parsers.re(
        r'"(?P<who>[^"]+)" шле на порт qBittorrent "(?P<method>[A-Z]+)" "(?P<path>[^"]+)" з тілом "(?P<body>.*)" і отримує (?P<status>\d+)'
    )
)
def send_with_body(
    world: World, who: str, method: str, path: str, body: str, status: str
) -> None:
    world.visit(who, method, path, body=body.replace('\\"', '"'))
    assert world.response.status_code == int(status), world.response.text


@then(
    parsers.re(
        r'qBittorrent отримав "(?P<method>[A-Z]+) (?P<target>\S+)" з тілом "(?P<body>.*)"'
    )
)
def got_request(
    qbittorrent: FakeQBittorrentWeb, method: str, target: str, body: str
) -> None:
    wanted = body.replace('\\"', '"').encode()
    assert any(
        (seen.method, seen.target, seen.body) == (method, target, wanted)
        for seen in qbittorrent.seen
    ), qbittorrent.seen


@then(parsers.parse('qBittorrent не отримав "{method} {target}"'))
def did_not_get(qbittorrent: FakeQBittorrentWeb, method: str, target: str) -> None:
    assert all(
        (seen.method, seen.target) != (method, target) for seen in qbittorrent.seen
    )


@then(parsers.parse('"{who}" ще має доступ до qBittorrent'))
def still_has_access(world: World, who: str) -> None:
    world.visit(who, "GET", "/")
    assert world.response.status_code == 200, world.response.text


@then(parsers.parse('"{who}" не має доступу до qBittorrent'))
def has_no_access(world: World, who: str) -> None:
    world.visit(who, "GET", "/")
    assert world.response.status_code == 403
    assert CLOSED in world.response.text


@then("кабінет читається")
def account_reads(world: World) -> None:
    world.board.cookies.clear()
    assert world.board.get("/board/account").status_code == 200


@then("кабінет каже, що qBittorrent з борди доступний")
def account_available(world: World) -> None:
    assert world.response.json().get("qbittorrent") == {
        "available": True,
        "command": None,
    }


@then(
    parsers.parse(
        'кабінет каже, що qBittorrent з борди недоступний, і радить "{command}"'
    )
)
def account_unavailable(world: World, command: str) -> None:
    world.board.cookies.clear()
    body = world.board.get("/board/account").json()
    assert body.get("qbittorrent") == {"available": False, "command": command}


@then(
    "в посиланні й у відповідях борди нема пароля qBittorrent, сесії slate і ключа доступу"
)
def no_secrets_in_bodies(world: World) -> None:
    assert "Оля" in world.keys, "натискання не дало ключа доступу"
    for secret in (PASSWORD, SESSION, world.keys.get("Оля", "no-key")):
        assert all(secret not in body for body in world.bodies if "<title>" not in body)


# Журнали самого тесту (клієнт, що пише адресу свого запиту, і pytest-bdd) — не журнали slate.
_TEST_LOGGERS = ("httpx", "httpcore", "pytest_bdd", "asyncio")


@then("в журналах нема пароля qBittorrent, сесії slate і ключа доступу")
def no_secrets_in_logs(world: World, caplog: pytest.LogCaptureFixture) -> None:
    assert "Оля" in world.keys, "натискання не дало ключа доступу"
    logs = "\n".join(
        record.getMessage()
        for record in caplog.records
        if not record.name.startswith(_TEST_LOGGERS)
    )
    for secret in (PASSWORD, SESSION, world.keys.get("Оля", "no-key")):
        assert secret not in logs
