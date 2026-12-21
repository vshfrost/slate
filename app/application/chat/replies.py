"""Тексти відповідей чату."""

from application.chat.commands import available_commands
from application.ports.messenger import OutgoingMessage


def no_access() -> OutgoingMessage:
    return OutgoingMessage(
        title="Немає доступу",
        text="У тебе немає доступу до цієї дії.",
    )


def welcome(name: str) -> OutgoingMessage:
    return OutgoingMessage(
        title=f"Вітаю, {name}!" if name else "Вітаю!",
        text="Тепер ти користувач slate.",
    )


def unknown_command() -> OutgoingMessage:
    return OutgoingMessage(
        title="Невідома команда",
        text=f"Доступні команди: {available_commands()}",
    )


def find_hint() -> OutgoingMessage:
    return OutgoingMessage(title="🔎 Пошук", text="Напиши назву: /find дюна 2")


def unknown_action() -> OutgoingMessage:
    return OutgoingMessage(
        title="Невідома дія",
        text="Ця кнопка вже не працює. Напиши команду з меню.",
    )


def version(build: str) -> OutgoingMessage:
    return OutgoingMessage(title="Версія", text=f"slate {build}")
