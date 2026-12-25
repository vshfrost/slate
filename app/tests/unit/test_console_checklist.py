"""ConsolePrompter.checklist: читач списку підключено, без нього чи не в терміналі — `None` (питати рядками)."""

from collections.abc import Callable, Sequence

from application.ports.setup import ChecklistResult, ChecklistRow
from infrastructure.setup.prompts import ConsolePrompter

ROWS = [ChecklistRow("YTS", "фільми англійською", marked=True)]


def _prompter(
    reader: Callable[
        [str, Sequence[ChecklistRow], Sequence[str]], ChecklistResult | None
    ]
    | None = None,
) -> ConsolePrompter:
    return ConsolePrompter(
        read=input, read_secret=input, write=print, read_checklist=reader
    )


def test_without_a_reader_there_is_no_checklist() -> None:
    assert _prompter().checklist("prowlarr:indexers", "Де шукати?", ROWS) is None


def test_not_a_terminal_reader_answer_none_is_passed_on() -> None:
    prompter = _prompter(lambda heading, rows, actions: None)
    assert prompter.checklist("prowlarr:indexers", "Де шукати?", ROWS) is None


def test_reader_gets_heading_rows_and_extra_rows_and_its_result_comes_back() -> None:
    seen: list[tuple[str, Sequence[ChecklistRow], Sequence[str]]] = []

    def reader(
        heading: str, rows: Sequence[ChecklistRow], actions: Sequence[str]
    ) -> ChecklistResult:
        seen.append((heading, rows, actions))
        return ChecklistResult((False,), 1)

    result = _prompter(reader).checklist(
        "prowlarr:indexers", "Де шукати?", ROWS, ("Усі", "Пошук")
    )
    assert result == ChecklistResult((False,), 1)
    assert seen == [("Де шукати?", ROWS, ("Усі", "Пошук"))]
