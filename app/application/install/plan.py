"""План установлення: порядок кроків і що з них пропускається."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Literal

from application.install.steps import Step


@dataclass(frozen=True)
class PlanItem:
    number: int
    total: int
    key: str
    title: str
    action: Literal["install", "skip"]


def make_plan(steps: Sequence[Step], done: Collection[str]) -> list[PlanItem]:
    return [
        PlanItem(
            number,
            len(steps),
            step.key,
            step.title,
            "skip" if step.key in done else "install",
        )
        for number, step in enumerate(steps, start=1)
    ]
