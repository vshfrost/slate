"""Тексти відповідей чату."""

from application.chat.commands import available_commands
from application.ports.messenger import OutgoingMessage


def no_access() -> OutgoingMessage:
    # Однакова відповідь і невідомій людині, і тому, кому не вистачає ролі: не розкриває, що саме не так.
    return OutgoingMessage(
        title="Немає доступу",
        text="У тебе немає доступу до цієї дії.",
    )


def unknown_command() -> OutgoingMessage:
    return OutgoingMessage(
        title="Невідома команда",
        text=f"Доступні команди: {available_commands()}",
    )


def unknown_action() -> OutgoingMessage:
    return OutgoingMessage(
        title="Невідома дія",
        text="Ця кнопка вже не працює. Напиши команду з меню.",
    )


def version(build: str) -> OutgoingMessage:
    return OutgoingMessage(title="Версія", text=f"slate {build}")
