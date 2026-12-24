"""Канал, яким людина говорить зі slate."""

from enum import StrEnum

# Прибраний канал: значення лишається у старих slate.env і записах журналу.
REMOVED_CHANNEL = "notificator"
REMOVED_CHANNEL_NOTE = "канал notificator прибрано зі slate"
REMOVED_CHANNEL_ADVICE = "slate setup telegram"
REMOVED_CHANNEL_REFUSAL = f"{REMOVED_CHANNEL_NOTE}: виконай `{REMOVED_CHANNEL_ADVICE}`"


class Channel(StrEnum):
    BOARD = "board"
    TELEGRAM = "telegram"

    @classmethod
    def parse(cls, value: object) -> Channel | None:
        """Канал із даних задачі чи запису; відсутнє й невідоме значення — `None`."""
        if not isinstance(value, str):
            return None
        try:
            return cls(value)
        except ValueError:
            return None
