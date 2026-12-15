"""Id людини в каналі чату."""

import pytest

from domain.identity.user import ChatUserId
from domain.shared.errors import InvalidValue


def test_value_is_stripped_of_surrounding_whitespace() -> None:
    assert ChatUserId(" 1001 ").value == "1001"


def test_same_id_gives_equal_values() -> None:
    assert ChatUserId("1001") == ChatUserId("1001")
    assert ChatUserId("1001") != ChatUserId("1002")


@pytest.mark.parametrize("raw", ["", "   ", "a b", "12\t34", "x" * 65])
def test_malformed_id_is_rejected(raw: str) -> None:
    with pytest.raises(InvalidValue) as caught:
        ChatUserId(raw)
    assert caught.value.field == "chat_user_id"


def test_id_at_length_limit_is_accepted() -> None:
    assert ChatUserId("9" * 64).value == "9" * 64
