"""Тексти відповідей чату."""

from application.chat.commands import FIND_BUTTON, available_commands
from application.ports.messenger import OutgoingMessage
from domain.identity.ids import UserId


def no_access() -> OutgoingMessage:
    return OutgoingMessage(
        title="Немає доступу",
        text="У тебе немає доступу до цієї дії.",
        keyboard_button=FIND_BUTTON,
        local=True,
    )


def welcome(name: str) -> OutgoingMessage:
    return OutgoingMessage(
        title=f"Вітаю, {name}!" if name else "Вітаю!",
        text="Тепер ти користувач slate.",
        keyboard_button=FIND_BUTTON,
        local=True,
    )


def unknown_command() -> OutgoingMessage:
    return OutgoingMessage(
        title="Невідома команда",
        text=f"Доступні команди: {available_commands()}",
        keyboard_button=FIND_BUTTON,
        local=True,
    )


def find_hint() -> OutgoingMessage:
    return OutgoingMessage(
        title="🔎 Пошук", text="Напиши назву: /find дюна 2", local=True
    )


def find_question(user_id: UserId) -> OutgoingMessage:
    return OutgoingMessage(
        title="🔎 Пошук", text="Що шукати?", mention=user_id, local=True
    )


def unknown_action() -> OutgoingMessage:
    return OutgoingMessage(
        title="Невідома дія",
        text="Ця кнопка вже не працює. Напиши команду з меню.",
        local=True,
    )


def version(build: str) -> OutgoingMessage:
    return OutgoingMessage(
        title="Версія", text=f"slate {build}", keyboard_button=FIND_BUTTON, local=True
    )
