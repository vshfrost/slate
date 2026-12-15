"""Порт генератора ID: domain і application не викликають uuid4() самі."""

from typing import Protocol
from uuid import UUID


class IdGenerator(Protocol):
    def new(self) -> UUID: ...
