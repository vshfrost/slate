"""Кроки для features/api_lan_guard.feature."""

import socket
from dataclasses import dataclass
from typing import Any

import pytest
from pydantic import AnyHttpUrl, SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from bootstrap.api import create_app
from bootstrap.settings import Settings

scenarios("features/api_lan_guard.feature")

_WEBHOOK_SECRET = "webhook-secret-0123456789"  # noqa: S105 — тестове значення
_ERROR_KEYS = {"code", "message", "field_errors", "correlation_id"}


@dataclass
class World:
    server_name: str = "slate-box"
    lan_ip: str = "192.168.1.20"
    allowed: tuple[str, ...] = ()
    callback: str = "http://notificator.invalid/chat/action"
    response: Any = None


@pytest.fixture
def world() -> World:
    return World()


def _client(
    world: World, monkeypatch: pytest.MonkeyPatch, database_url: str
) -> TestClient:
    monkeypatch.setattr(socket, "gethostname", lambda: world.server_name)
    settings = Settings(
        environment="test",
        database_url=SecretStr(database_url),
        lan_ip=world.lan_ip,
        allowed_hosts=world.allowed,
        chat_token=SecretStr("c" * 16),
        notificator_url=AnyHttpUrl("http://notificator.invalid"),
        notificator_token=SecretStr("n" * 16),
        chat_callback_url=AnyHttpUrl(world.callback),
        jellyfin_webhook_secret=SecretStr(_WEBHOOK_SECRET),
    )
    return TestClient(create_app(settings), base_url="http://192.168.1.20:8000")


@pytest.fixture
def client(
    world: World, monkeypatch: pytest.MonkeyPatch, database_url: str
) -> TestClient:
    return _client(world, monkeypatch, database_url)


@given(parsers.parse('API slate на сервері "{name}" з адресою "{ip}"'))
def server(world: World, name: str, ip: str) -> None:
    world.server_name = name
    world.lan_ip = ip


@given(parsers.parse('в налаштуваннях дозволено ім\'я "{name}"'))
def allow_name(world: World, name: str) -> None:
    world.allowed = (name,)


@given(parsers.parse('чат через notificator із зворотною адресою "{url}"'))
def callback(world: World, url: str) -> None:
    world.callback = url


def _send(client: TestClient, method: str, path: str, headers: dict[str, str]) -> Any:
    return client.request(method, path, headers=headers)


@when(parsers.parse('надсилають {method} "{path}" із Host "{host}"'))
def with_host(
    client: TestClient, world: World, method: str, path: str, host: str
) -> None:
    world.response = _send(client, method, path, {"Host": host})


@when(parsers.parse('надсилають {method} "{path}" із Origin "{origin}"'))
def with_origin(
    client: TestClient, world: World, method: str, path: str, origin: str
) -> None:
    world.response = _send(client, method, path, {"Origin": origin})


@when(parsers.parse('надсилають {method} "{path}" без Origin'))
def without_origin(client: TestClient, world: World, method: str, path: str) -> None:
    world.response = _send(client, method, path, {})


@when(
    parsers.parse('надсилають {method} "{path}" із Host "{host}" і Origin "{origin}"')
)
def with_both(
    client: TestClient, world: World, method: str, path: str, host: str, origin: str
) -> None:
    world.response = _send(client, method, path, {"Host": host, "Origin": origin})


def _last(world: World) -> Any:
    assert world.response is not None
    return world.response


@then(parsers.parse("відповідь {status:d}"))
def status_is(world: World, status: int) -> None:
    assert _last(world).status_code == status


@then(parsers.parse('відповідь {status:d} з кодом "{code}"'))
def status_and_code(world: World, status: int, code: str) -> None:
    response = _last(world)
    assert response.status_code == status
    assert response.json()["code"] == code


@then(parsers.parse("відповідь {status:d} у єдиному форматі помилок"))
def uniform_error(world: World, status: int) -> None:
    response = _last(world)
    assert response.status_code == status
    body = response.json()
    assert set(body) == _ERROR_KEYS
    assert isinstance(body["field_errors"], list)


@then(parsers.parse('у відповіді нема "{text}"'))
def not_in_body(world: World, text: str) -> None:
    assert text not in _last(world).text


@then(parsers.parse('чужий Host "{host}" відхиляється'))
def foreign_host_rejected(client: TestClient, host: str) -> None:
    response = _send(client, "GET", "/healthz", {"Host": host})
    assert response.status_code == 403
    assert response.json()["code"] == "host_not_allowed"


@then(parsers.parse('чужий Origin "{origin}" на POST відхиляється'))
def foreign_origin_rejected(client: TestClient, origin: str) -> None:
    response = _send(client, "POST", "/jellyfin/webhook", {"Origin": origin})
    assert response.status_code == 403
    assert response.json()["code"] == "origin_not_allowed"
