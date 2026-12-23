"""Кроки для features/board_prowlarr.feature: кнопка в кабінеті, дозвіл і проксі Prowlarr; Prowlarr — фейк."""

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

from bootstrap.api import create_app, proxy_of
from bootstrap.settings import Settings
from tests.support.clock import FakeClock
from tests.support.messenger import FakeMessenger
from tests.support.prowlarr_web import FakeProwlarrWeb
from tests.support.torrents import FakeDownloads

scenarios("features/board_prowlarr.feature")

API_KEY = "PROWLARR-KEY-SECRET"
PASSWORD = "PROWLARR-PASSWORD-SECRET"  # noqa: S105 (тестовий, не секрет)
COOKIE = "slate_prowlarr"
CLOSED = "Доступ до Prowlarr закрито"
PAGE = b"<title>Prowlarr</title>"
PROXY_HOST = "192.168.1.20:8092"


@dataclass
class World:
    board: TestClient
    proxy: TestClient
    clock: FakeClock
    prowlarr: FakeProwlarrWeb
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
        "prowlarr_user": "slate",
        "prowlarr_password": SecretStr(PASSWORD),
        "prowlarr_api_key": SecretStr(API_KEY),
        "prowlarr_proxy_port": 8092,
    }


@pytest.fixture
def prowlarr() -> FakeProwlarrWeb:
    return FakeProwlarrWeb("slate", PASSWORD)


@pytest.fixture
def world(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    clock: FakeClock,
    config: dict[str, Any],
    prowlarr: FakeProwlarrWeb,
    caplog: pytest.LogCaptureFixture,
) -> Iterator[World]:
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr("bootstrap.container.SystemClock", lambda: clock)
    monkeypatch.setattr("bootstrap.container.ProwlarrWebSession", lambda **_: prowlarr)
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
        TestClient(proxy_of(app), base_url=f"http://{PROXY_HOST}") as proxy,
    ):
        yield World(board, proxy, clock, prowlarr)


# --- Дано ---


@given("slate знає логін Prowlarr, а Prowlarr працює")
def known_login() -> None:
    """Типові налаштування й фейк уже такі."""


@given("Prowlarr не працює")
def prowlarr_down(prowlarr: FakeProwlarrWeb) -> None:
    prowlarr.down = True


@given("Prowlarr чекає інший пароль, ніж знає slate")
def other_password(prowlarr: FakeProwlarrWeb) -> None:
    prowlarr.credentials = ("slate", "ІНШИЙ-ПАРОЛЬ")


@given("slate не знає логіна Prowlarr")
def no_login(config: dict[str, Any]) -> None:
    config["prowlarr_user"] = ""
    config["prowlarr_password"] = SecretStr("")


@given("порту проксі Prowlarr не задано")
def no_port(config: dict[str, Any]) -> None:
    config["prowlarr_proxy_port"] = None


# --- Коли ---


def _click(world: World, who: str, host: str = "192.168.1.20:8000") -> None:
    world.board.cookies.clear()
    response = world.remember(
        world.board.post(
            "/board/prowlarr/access",
            headers={"Host": host, "Origin": f"http://{host}"},
        )
    )
    world.cookie = SimpleCookie()
    for header in response.headers.get_list("set-cookie"):
        world.cookie.load(header)
    if COOKIE in world.cookie and world.cookie[COOKIE].value:
        world.keys[who] = world.cookie[COOKIE].value


@when(parsers.parse('"{who}" натискає Prowlarr у кабінеті з адресою "{host}"'))
def click_with_host(world: World, who: str, host: str) -> None:
    _click(world, who, host)


@when(parsers.parse('"{who}" натискає Prowlarr у кабінеті'))
def click(world: World, who: str) -> None:
    _click(world, who)


@when(
    parsers.parse(
        '"{who}" відкриває на порту Prowlarr "{path}" з кукі "{cookie}" і заголовком Authorization "{auth}"'
    )
)
def visit_with_credentials(
    world: World, who: str, path: str, cookie: str, auth: str
) -> None:
    key = world.keys.get(who, "no-key")
    world.visit(
        who, "GET", path, Cookie=f"{COOKIE}={key}; {cookie}", Authorization=auth
    )


@when(parsers.parse('"{who}" відкриває на порту Prowlarr "{path}" за адресою "{host}"'))
def visit_with_host(world: World, who: str, path: str, host: str) -> None:
    world.visit(who, "GET", path, Host=host)


@when(parsers.parse('"{who}" відкриває на порту Prowlarr "{path}"'))
def visit(world: World, who: str, path: str) -> None:
    world.visit(who, "GET", path)


@when(parsers.parse('хтось відкриває на порту Prowlarr "{path}" з ключем "{key}"'))
def visit_with_key(world: World, path: str, key: str) -> None:
    world.keys["хтось"] = key
    world.visit("хтось", "GET", path)


@when(parsers.parse('"{who}" просить на порту Prowlarr WebSocket "{path}"'))
def visit_websocket(world: World, who: str, path: str) -> None:
    world.visit(who, "GET", path, Connection="Upgrade", Upgrade="websocket")


@when(
    parsers.parse(
        '"{who}" шле на порт Prowlarr "{method}" "{path}" з чужого сайту "{origin}"'
    )
)
def visit_from_foreign_site(
    world: World, who: str, method: str, path: str, origin: str
) -> None:
    world.visit(who, method, path, Origin=origin)


@when(parsers.parse('Prowlarr на "{method} {path}" відповідає {status:d}'))
def prowlarr_answers(
    world: World, prowlarr: FakeProwlarrWeb, method: str, path: str, status: int
) -> None:
    prowlarr.answers[method, path] = (status, b"{}")


@when("сесія Prowlarr закінчилась")
def session_expired(prowlarr: FakeProwlarrWeb) -> None:
    prowlarr.expire_sessions()


@when(parsers.parse('"{who}" закриває вкладку Prowlarr'))
def close_tab(world: World, who: str) -> None:
    world.board.cookies.clear()
    world.remember(
        world.board.delete(
            "/board/prowlarr/access",
            headers={"Cookie": f"{COOKIE}={world.keys.get(who, 'no-key')}"},
        )
    )


def _signal(world: World, who: str) -> None:
    world.board.cookies.clear()
    world.remember(
        world.board.put(
            "/board/prowlarr/access",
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


@when("Prowlarr перестає працювати")
def goes_down(prowlarr: FakeProwlarrWeb) -> None:
    prowlarr.down = True


@when("Prowlarr знову працює")
def comes_back(prowlarr: FakeProwlarrWeb) -> None:
    prowlarr.down = False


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


@then(parsers.parse("відповідь {status:d} зі сторінкою Prowlarr"))
def status_with_page(world: World, status: int) -> None:
    assert world.response.status_code == status, world.response.text
    assert PAGE in world.response.content


@then(parsers.parse('посилання на Prowlarr "{url}"'))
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


@then("Prowlarr не отримав жодного запиту")
def nothing_sent(prowlarr: FakeProwlarrWeb) -> None:
    assert prowlarr.seen == []


@then("Prowlarr отримав кукі входу, який slate взяв сам")
def got_login_cookie(prowlarr: FakeProwlarrWeb) -> None:
    assert prowlarr.logins == 1
    assert prowlarr.seen != []
    assert prowlarr.seen[-1].headers["cookie"] == "ProwlarrAuth=session-1"


@then("Prowlarr отримав лише кукі входу slate і не отримав Authorization")
def got_only_slate_cookie(prowlarr: FakeProwlarrWeb) -> None:
    assert prowlarr.seen != []
    sent = prowlarr.seen[-1].headers
    assert sent["cookie"] == "ProwlarrAuth=session-1"
    assert "authorization" not in sent


@then("відповідь не ставить кукі")
def no_cookie_set(world: World) -> None:
    assert world.response.status_code == 200
    assert world.response.headers.get_list("set-cookie") == []


@then(
    parsers.re(
        r'"(?P<who>[^"]+)" шле на порт Prowlarr "(?P<method>[A-Z]+)" "(?P<path>[^"]+)" з тілом "(?P<body>.*)" і отримує (?P<status>\d+)'
    )
)
def send_with_body(
    world: World, who: str, method: str, path: str, body: str, status: str
) -> None:
    world.visit(who, method, path, body=body.replace('\\"', '"'))
    assert world.response.status_code == int(status), world.response.text


@then(
    parsers.re(
        r'Prowlarr отримав "(?P<method>[A-Z]+) (?P<target>\S+)" з тілом "(?P<body>.*)"'
    )
)
def got_request(prowlarr: FakeProwlarrWeb, method: str, target: str, body: str) -> None:
    wanted = body.replace('\\"', '"').encode()
    assert any(
        (seen.method, seen.target, seen.body) == (method, target, wanted)
        for seen in prowlarr.seen
    ), prowlarr.seen


@then(parsers.parse('Prowlarr не отримав "{method} {target}"'))
def did_not_get(prowlarr: FakeProwlarrWeb, method: str, target: str) -> None:
    assert all((seen.method, seen.target) != (method, target) for seen in prowlarr.seen)


@then(parsers.parse('"{who}" ще має доступ до Prowlarr'))
def still_has_access(world: World, who: str) -> None:
    world.visit(who, "GET", "/")
    assert world.response.status_code == 200, world.response.text


@then(parsers.parse('"{who}" не має доступу до Prowlarr'))
def has_no_access(world: World, who: str) -> None:
    world.visit(who, "GET", "/")
    assert world.response.status_code == 403
    assert CLOSED in world.response.text


@then("кабінет читається")
def account_reads(world: World) -> None:
    world.board.cookies.clear()
    assert world.board.get("/board/account").status_code == 200


@then("кабінет каже, що Prowlarr з борди доступний")
def account_available(world: World) -> None:
    assert world.response.json().get("prowlarr") == {"available": True, "command": None}


@then(
    parsers.parse('кабінет каже, що Prowlarr з борди недоступний, і радить "{command}"')
)
def account_unavailable(world: World, command: str) -> None:
    world.board.cookies.clear()
    body = world.board.get("/board/account").json()
    assert body.get("prowlarr") == {"available": False, "command": command}


@then(
    "ні в одній відповіді борди нема ключа API, пароля Prowlarr і ключа доступу в тілі"
)
def no_secrets_in_bodies(world: World) -> None:
    assert "Оля" in world.keys, "натискання не дало ключа доступу"
    for secret in (API_KEY, PASSWORD, world.keys.get("Оля", "no-key")):
        assert all(secret not in body for body in world.bodies if "<title>" not in body)


# Журнали самого тесту (клієнт, що пише адресу свого запиту, і pytest-bdd) — не журнали slate.
_TEST_LOGGERS = ("httpx", "httpcore", "pytest_bdd", "asyncio")


@then("в журналах нема ключа API, пароля Prowlarr і ключа доступу")
def no_secrets_in_logs(world: World, caplog: pytest.LogCaptureFixture) -> None:
    assert "Оля" in world.keys, "натискання не дало ключа доступу"
    logs = "\n".join(
        record.getMessage()
        for record in caplog.records
        if not record.name.startswith(_TEST_LOGGERS)
    )
    for secret in (API_KEY, PASSWORD, world.keys.get("Оля", "no-key")):
        assert secret not in logs
