"""Звідки зараз розмова: канал, у якому людина написала чи натиснула кнопку.

Обробники чату ставлять канал на час однієї розмови. Те, що slate шле пізніше з воркера, каналу не має.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from domain.identity.channel import Channel

_CHANNEL: ContextVar[Channel | None] = ContextVar("slate_channel", default=None)


def current() -> Channel | None:
    """`None` — задача воркера чи інше місце без каналу."""
    return _CHANNEL.get()


@contextmanager
def acting_from(channel: Channel | None) -> Iterator[None]:
    token = _CHANNEL.set(channel)
    try:
        yield
    finally:
        _CHANNEL.reset(token)
