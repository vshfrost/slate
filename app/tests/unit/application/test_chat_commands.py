"""Розбір тексту з чату в дію."""

import pytest

from application.chat.commands import parse_command
from domain.identity.access import Action


@pytest.mark.parametrize(
    "text",
    ["/version", "/VERSION", "/Version", "  /version", "/version зараз", "/version\n"],
)
def test_version_command_is_recognized(text: str) -> None:
    assert parse_command(text) is Action.VERSION


@pytest.mark.parametrize(
    "text", ["", "version", "привіт", "/", "/versions", "/unknown", "x /version"]
)
def test_anything_else_is_not_a_command(text: str) -> None:
    assert parse_command(text) is None


def test_wait_command_is_recognized() -> None:
    assert parse_command("/wait") is Action.WAIT


@pytest.mark.parametrize(
    ("text", "action"),
    [
        ("/watched", Action.WATCHED),
        ("/WATCHED", Action.WATCHED),
        ("/log Dune", Action.LOG),
        ("/log", Action.LOG),
        ("/series", Action.SERIES),
    ],
)
def test_history_commands_are_recognized(text: str, action: Action) -> None:
    assert parse_command(text) is action
