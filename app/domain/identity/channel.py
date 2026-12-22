"""Канал, яким людина говорить зі slate."""

from enum import StrEnum


class Channel(StrEnum):
    BOARD = "board"
    TELEGRAM = "telegram"
    NOTIFICATOR = "notificator"

    @classmethod
    def parse(cls, value: object) -> Channel | None:
        """Канал із даних задачі чи запису; відсутнє й невідоме значення — `None`."""
        if not isinstance(value, str):
            return None
        try:
            return cls(value)
        except ValueError:
            return None
