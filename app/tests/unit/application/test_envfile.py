"""Правки slate.env: підстановка значення з коментаря, додавання, решта рядків недоторкана."""

from application.install.envfile import has_setting, with_setting

URL = "postgresql+psycopg://slate:s3cret@127.0.0.1:5432/slate"


def test_commented_example_is_replaced_in_place() -> None:
    text = (
        "A=1\n# SLATE_DATABASE_URL=postgresql+psycopg://slate:<пароль>@x/slate\nB=2\n"
    )
    assert with_setting(text, "SLATE_DATABASE_URL", URL) == (
        f"A=1\nSLATE_DATABASE_URL={URL}\nB=2\n"
    )


def test_existing_value_is_replaced() -> None:
    assert with_setting("K=old\n", "K", "new") == "K=new\n"


def test_missing_setting_is_added_at_the_end() -> None:
    assert with_setting("A=1\n", "K", "v") == "A=1\nK=v\n"


def test_text_without_final_newline_gets_one_before_the_new_line() -> None:
    assert with_setting("A=1", "K", "v") == "A=1\nK=v\n"


def test_other_keys_with_the_same_prefix_are_not_touched() -> None:
    assert with_setting("KEY_X=1\n", "KEY", "v") == "KEY_X=1\nKEY=v\n"


def test_has_setting_sees_only_an_uncommented_line() -> None:
    assert has_setting("A=1\nK=v\n", "K")
    assert not has_setting("# K=v\n", "K")
    assert not has_setting("A=1\n", "K")
