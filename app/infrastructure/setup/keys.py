"""Відповідь «так/ні» з клавіатури: Esc — окрема клавіша, а не початок послідовності стрілки."""

from typing import IO

ESCAPE = "\x1b"  # що повертає `read_answer`, коли натиснуто саму Esc


def read_answer(
    question: str, *, fd: int | None = None, out: IO[str] | None = None
) -> str:
    raise NotImplementedError("SL-167: читання відповіді з Esc")
