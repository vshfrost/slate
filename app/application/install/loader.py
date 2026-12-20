"""Порт лоадера кроку `slate install`. Реалізує infrastructure; поза терміналом лоадера нема."""

from typing import Literal, Protocol

Status = Literal["готово", "пропущено", "помилка"]


class StepLoader(Protocol):
    def begin(self, label: str) -> None: ...

    def finish(self, label: str, status: Status) -> None: ...

    def close(self) -> None: ...
