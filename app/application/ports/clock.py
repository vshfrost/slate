"""Порт годинника: час у core дає лише він."""

from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """Поточний момент, aware UTC."""
        ...
