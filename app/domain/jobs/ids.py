"""ID сутностей контексту jobs."""

from dataclasses import dataclass
from typing import ClassVar

from domain.shared.ids import EntityId


@dataclass(frozen=True, slots=True)
class JobId(EntityId):
    field_name: ClassVar[str] = "job_id"
