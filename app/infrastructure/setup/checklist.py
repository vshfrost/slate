"""Список з позначками в терміналі: стрілки, пробіл, Enter."""

from collections.abc import Sequence
from typing import IO

from application.ports.setup import ChecklistResult, ChecklistRow


def read_checklist(
    heading: str,
    rows: Sequence[ChecklistRow],
    actions: Sequence[str] = (),
    *,
    fd: int | None = None,
    out: IO[str] | None = None,
) -> ChecklistResult | None:
    raise NotImplementedError
