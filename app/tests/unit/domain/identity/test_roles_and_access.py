"""Ролі й політика доступу до дій."""

import pytest

from domain.identity.access import ACTION_ROLES, Action, allowed
from domain.identity.role import Role


def test_admin_satisfies_admin_and_user_requirements() -> None:
    assert Role.ADMIN.satisfies(Role.ADMIN)
    assert Role.ADMIN.satisfies(Role.USER)


def test_user_satisfies_only_user_requirement() -> None:
    assert Role.USER.satisfies(Role.USER)
    assert not Role.USER.satisfies(Role.ADMIN)


@pytest.mark.parametrize("role", [Role.ADMIN, Role.USER])
def test_version_is_allowed_for_both_roles(role: Role) -> None:
    assert allowed(role, Action.VERSION)


def test_default_policy_requires_user_role_for_version() -> None:
    assert ACTION_ROLES[Action.VERSION] is Role.USER


def test_admin_only_action_is_denied_to_user() -> None:
    policy = {Action.VERSION: Role.ADMIN}
    assert not allowed(Role.USER, Action.VERSION, policy)
    assert allowed(Role.ADMIN, Action.VERSION, policy)


def test_action_missing_from_policy_is_denied_even_to_admin() -> None:
    assert not allowed(Role.ADMIN, Action.VERSION, {})


def test_roles_have_stable_values() -> None:
    assert (Role.ADMIN.value, Role.USER.value) == ("admin", "user")
    assert Role("admin") is Role.ADMIN


def test_history_is_open_to_user() -> None:
    assert allowed(Role.USER, Action.WATCHED)


@pytest.mark.parametrize("action", [Action.NOTE])
def test_notes_and_manual_records_are_for_admin_only(action: Action) -> None:
    assert not allowed(Role.USER, action)
    assert allowed(Role.ADMIN, action)


def test_log_journal_is_open_to_user() -> None:
    assert allowed(Role.USER, Action.LOG)
