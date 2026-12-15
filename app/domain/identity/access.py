"""Які дії є в slate і яка роль потрібна для кожної."""

from collections.abc import Mapping
from enum import StrEnum

from domain.identity.role import Role


class Action(StrEnum):
    VERSION = "version"


ACTION_ROLES: Mapping[Action, Role] = {Action.VERSION: Role.USER}


def allowed(
    role: Role, action: Action, policy: Mapping[Action, Role] = ACTION_ROLES
) -> bool:
    """Роль може виконати дію, якщо вона не нижча за потрібну. Дії без запису в політиці заборонені всім."""
    required = policy.get(action)
    return required is not None and role.satisfies(required)
