"""ID сутностей контексту identity."""

from dataclasses import dataclass
from typing import ClassVar

from domain.shared.ids import EntityId


@dataclass(frozen=True, slots=True)
class UserId(EntityId):
    field_name: ClassVar[str] = "user_id"


@dataclass(frozen=True, slots=True)
class GrantId(EntityId):
    field_name: ClassVar[str] = "grant_id"
