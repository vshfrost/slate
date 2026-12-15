"""Роль користувача: що йому дозволено робити в slate."""

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    USER = "user"

    def satisfies(self, required: Role) -> bool:
        """Чи достатньо цієї ролі для дії, що вимагає `required`: admin може все, що user."""
        return self is Role.ADMIN or self is required
