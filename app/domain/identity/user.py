"""Користувач slate: роль і прив'язка до id людини в каналі чату."""

from dataclasses import dataclass

from domain.identity.ids import UserId
from domain.identity.role import Role
from domain.shared.errors import InvalidValue

_MAX_LENGTH = 64


@dataclass(frozen=True, slots=True)
class ChatUserId:
    """Id людини в каналі чату (у Telegram — число). Непрозорий рядок без пробілів, до 64 символів."""

    value: str

    def __post_init__(self) -> None:
        value = self.value.strip()
        if not value or len(value) > _MAX_LENGTH or any(c.isspace() for c in value):
            raise InvalidValue(
                "chat_user_id",
                f"Id в каналі: непорожній рядок без пробілів, до {_MAX_LENGTH} символів",
            )
        object.__setattr__(self, "value", value)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class User:
    id: UserId
    chat_user_id: ChatUserId
    role: Role
