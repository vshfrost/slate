"""Генератор ID на uuid4: єдине місце, де його викликає застосунок."""

from uuid import UUID, uuid4


class UuidGenerator:
    def new(self) -> UUID:
        return uuid4()
