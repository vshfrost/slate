"""Кроки для features/setup_prompts.feature: питання «так/ні» у консолі."""

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from infrastructure.setup.keys import ESCAPE
from infrastructure.setup.prompts import ConsolePrompter

scenarios("features/setup_prompts.feature", "features/setup_prompts_letters.feature")


class Console:
    """Консоль людини: що вона вводить, що їй показано (питання й повідомлення)."""

    def __init__(self) -> None:
        self.inputs: list[str] = []
        self.questions: list[str] = []
        self.said: list[str] = []
        self.answer: bool | None = None

    def read(self, question: str) -> str:
        self.questions.append(question)
        return self.inputs.pop(0) if self.inputs else ""

    def secret(self, question: str) -> str:
        raise AssertionError("тут нема прихованого вводу")


@pytest.fixture
def console() -> Console:
    return Console()


@given("людина просто натискає Enter")
def presses_enter(console: Console) -> None:
    console.inputs = [""]


@given("людина натискає Esc")
def presses_escape(console: Console) -> None:
    console.inputs = [ESCAPE]


@given(parsers.parse('людина вводить "{text}"'))
def types(console: Console, text: str) -> None:
    console.inputs = [text.replace("\\x1b", ESCAPE)]


@given(parsers.parse('людина вводить спершу "{first}", потім "{second}"'))
def types_twice(console: Console, first: str, second: str) -> None:
    console.inputs = [first.replace("\\x1b", ESCAPE), second]


@when(
    parsers.parse("майстер ставить питання «{text}» з типовою відповіддю «{default}»")
)
def asks(console: Console, text: str, default: str) -> None:
    prompter = ConsolePrompter(
        read=console.read,
        read_secret=console.secret,
        write=console.said.append,
        read_yes_no=console.read,
    )
    console.answer = prompter.confirm("test:question", text, default=default == "так")


@then(parsers.parse("на екрані питання «{shown}»"))
def question_shown(console: Console, shown: str) -> None:
    assert console.questions
    assert set(console.questions) == {shown}


@then(parsers.parse("відповідь майстра — «{answer}»"))
def answer_is(console: Console, answer: str) -> None:
    assert console.answer is (answer == "так")


@then("майстер пояснив, що вводити")
def explained(console: Console) -> None:
    assert console.said
    assert set(console.said) == {"Відповідайте y (чи Enter) — так, n (чи Esc) — ні."}


@then("питання поставлено один раз")
def asked_once(console: Console) -> None:
    assert len(console.questions) == 1


@then("питання поставлено двічі")
def asked_twice(console: Console) -> None:
    assert len(console.questions) == 2
