"""Користувач slate: роль і прив'язка до id людини в каналі чату."""

from dataclasses import dataclass

from domain.identity.ids import UserId
from domain.identity.role import Role


@dataclass(frozen=True, slots=True)
class ChatUserId:
    """Id людини в каналі чату (у Telegram — число). Непрозорий рядок без пробілів, до 64 символів."""

    value: str

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class User:
    id: UserId
    chat_user_id: ChatUserId
    role: Role
