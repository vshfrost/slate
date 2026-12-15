"""Порт журналу доступу: подія «відмовлено» без тексту повідомлення й без імені людини."""

from typing import Protocol


class AccessLog(Protocol):
    def denied(self, *, chat_user_id: str, action: str | None, reason: str) -> None:
        """`reason`: `unknown_user` або `role`; `action` — `None`, якщо дію ще не розпізнано."""
        ...
