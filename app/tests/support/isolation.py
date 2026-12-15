"""Ізоляція core-тестів: мережа й файлова система під час тесту заборонені.

Domain і application не мають IO, тож core-тест, що відкрив файл чи сокет, — це
дефект у тесті або в коді. Захист діє лише під час виконання тесту: збирання тестів
(імпорт модулів, читання .feature) іде до нього.
"""

import builtins
import io
import os
import socket
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import NoReturn

import pytest


class CoreIsolationError(AssertionError):
    """Core-тест спробував IO."""


def _deny(what: str) -> Callable[..., NoReturn]:
    def blocked(*_args: object, **_kwargs: object) -> NoReturn:
        raise CoreIsolationError(f"core-тест не може використовувати {what}")

    return blocked


@contextmanager
def deny_io(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(builtins, "open", _deny("файлову систему (open)"))
    monkeypatch.setattr(io, "open", _deny("файлову систему (io.open)"))
    monkeypatch.setattr(os, "open", _deny("файлову систему (os.open)"))
    monkeypatch.setattr(socket.socket, "connect", _deny("мережу (socket.connect)"))
    monkeypatch.setattr(socket, "create_connection", _deny("мережу"))
    monkeypatch.setattr(socket, "getaddrinfo", _deny("мережу (DNS)"))
    yield


@contextmanager
def deny_network_except(
    monkeypatch: pytest.MonkeyPatch, host: str, port: int
) -> Iterator[None]:
    """BDD: мережа заборонена, крім з'єднання з Postgres сценарію (`host:port`).

    Файли тут не забороняємо: alembic читає скрипти міграцій, драйвери ліниво імпортують модулі.
    """

    def guarded_connect(
        original: Callable[..., object],
    ) -> Callable[..., object]:
        def connect(sock: socket.socket, address: object, *args: object) -> object:
            if address not in {(host, port), ("127.0.0.1", port), ("::1", port, 0, 0)}:
                raise CoreIsolationError(f"BDD-тест не може ходити в мережу: {address}")
            return original(sock, address, *args)

        return connect

    monkeypatch.setattr(
        socket.socket, "connect", guarded_connect(socket.socket.connect)
    )
    monkeypatch.setattr(socket, "create_connection", _deny("мережу"))
    yield
