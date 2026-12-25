"""Автоматична установка: питання «так/ні» без відповіді лишається зі своїм типовим значенням."""

import pytest

from infrastructure.setup.prompts import ScriptedPrompter


@pytest.mark.parametrize("default", [True, False])
def test_unanswered_question_keeps_its_default(default: bool) -> None:
    prompter = ScriptedPrompter({}, lambda _text: None)
    assert prompter.confirm("any:question", "Питання?", default=default) is default


def test_answer_from_file_wins_over_default() -> None:
    prompter = ScriptedPrompter({"q": False}, lambda _text: None)
    assert prompter.confirm("q", "Питання?", default=True) is False
