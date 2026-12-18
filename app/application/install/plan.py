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
    raise NotImplementedError
