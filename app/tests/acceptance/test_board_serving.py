"""Кроки для features/board_serving.feature."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from pydantic import AnyHttpUrl, SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from bootstrap import api
from bootstrap.api import create_app
from bootstrap.settings import Settings

scenarios("features/board_serving.feature")

_ERROR_KEYS = {"code", "message", "field_errors", "correlation_id"}
_PAGE = "<!doctype html><title>slate</title><div id=root></div>"
_SCRIPT = "console.log('board')"
# Підключення до бази не відкривається: рушій ледачий, а борда її не питає.
_DATABASE_URL = "postgresql+psycopg://slate:slate@127.0.0.1:1/slate"


@dataclass
class World:
    web_dir: Path | None = None
    response: Any = None


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def secret_file(tmp_path: Path) -> None:
    (tmp_path / "secret.txt").write_text("не для чужих")


def _client(world: World, *, base_url: str = "http://localhost") -> TestClient:
    settings = Settings(
        environment="test",
        database_url=SecretStr(_DATABASE_URL),
        chat_token=SecretStr("c" * 16),
        notificator_url=AnyHttpUrl("http://notificator.invalid"),
        notificator_token=SecretStr("n" * 16),
        chat_callback_url=AnyHttpUrl("http://notificator.invalid/chat/action"),
        web_dir=world.web_dir,
    )
    return TestClient(create_app(settings), base_url=base_url)


@given("зібрана борда з файлами index.html і assets/app.js")
def built_board(world: World, tmp_path: Path, secret_file: None) -> None:
    board = tmp_path / "board"
    (board / "assets").mkdir(parents=True)
    (board / "index.html").write_text(_PAGE)
    (board / "assets" / "app.js").write_text(_SCRIPT)
    world.web_dir = board


@given("теку борди не задано, а в релізі вона є")
def release_board(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = tmp_path / "release-board"
    release.mkdir()
    (release / "index.html").write_text(_PAGE)
    world.web_dir = None
    monkeypatch.setattr(api, "RELEASE_BOARD_DIR", release, raising=False)


@when(parsers.parse('відкривають "{path}"'))
def open_path(world: World, path: str) -> None:
    world.response = _client(world).get(path)


@when(parsers.parse('відкривають "{path}" із Host "{host}"'))
def open_with_host(world: World, path: str, host: str) -> None:
    world.response = _client(world, base_url=f"http://{host}").get(path)


def _last(world: World) -> Any:
    assert world.response is not None
    return world.response


@then(parsers.parse('відповідь {status:d} типу "{kind}"'))
def status_and_type(world: World, status: int, kind: str) -> None:
    response = _last(world)
    assert response.status_code == status
    assert response.headers["content-type"].split(";")[0] == kind


@then("у відповіді є сторінка борди")
def is_board_page(world: World) -> None:
    assert _last(world).text == _PAGE


@then(parsers.parse('у відповіді є "{text}"'))
def body_has(world: World, text: str) -> None:
    assert text in _last(world).text


@then(parsers.parse("відповідь {status:d} у єдиному форматі помилок"))
def uniform_error(world: World, status: int) -> None:
    response = _last(world)
    assert response.status_code == status
    assert set(response.json()) == _ERROR_KEYS
