"""Канал, яким людина говорить зі slate."""

from enum import StrEnum


class Channel(StrEnum):
    BOARD = "board"
    TELEGRAM = "telegram"
    NOTIFICATOR = "notificator"
