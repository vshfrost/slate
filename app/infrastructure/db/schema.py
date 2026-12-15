"""Повна схема адаптера: `Base.metadata` з усіма таблицями (для Alembic і тесту збігу зі схемою).

Нова таблиця контексту — імпорт її класу сюди.
"""

from infrastructure.db.base import Base

metadata = Base.metadata

__all__ = ["metadata"]
