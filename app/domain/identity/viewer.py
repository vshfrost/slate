"""Спільний акаунт: поки акаунт один, його створює міграція, а id відомий наперед.

Акаунт — це глядач (чиї перегляди), а не користувач Telegram чи автор дії.
"""

from typing import Final
from uuid import UUID

SHARED_VIEWER_ID: Final = UUID("a5e7ed00-0275-4000-8000-000000000001")
SHARED_VIEWER_NAME: Final = "Спільний"
