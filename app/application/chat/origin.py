"""Звідки зараз розмова: канал, у якому людина написала чи натиснула кнопку."""

from contextlib import AbstractContextManager

from domain.identity.channel import Channel


def current() -> Channel | None:
    """`None` — задача воркера чи інше місце без каналу."""
    raise NotImplementedError


def acting_from(channel: Channel | None) -> AbstractContextManager[None]:
    raise NotImplementedError
