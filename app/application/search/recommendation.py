"""Рекомендація версії: одна версія й спосіб — дивитися без завантаження чи завантажити (заглушка)."""

from dataclasses import dataclass
from typing import Literal

from application.ports.searches import SearchRecord
from application.search.owned import Owned


@dataclass(frozen=True, slots=True)
class Better:
    """Краща версія, яку зараз додати не можна."""

    n: int
    reason_code: Literal["no_space", "downloads_down", "unread"]
    reason: str
    missing_bytes: int | None = None


@dataclass(frozen=True, slots=True)
class Recommendation:
    n: int
    action: Literal["stream", "download"]
    reason_code: Literal["speed_ok", "download_better"]
    reason: str
    better: Better | None = None


@dataclass(frozen=True, slots=True)
class Advice:
    """Що радимо; `message` — чому не радимо нічого."""

    recommendation: Recommendation | None
    message: str | None


def recommend(record: SearchRecord, owned: Owned) -> Advice:
    return Advice(None, None)
