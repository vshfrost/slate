"""Клавіатура під полем вводу: спільна для повідомлень бота й майстра `slate setup`."""

from typing import Any


def reply_keyboard(button: str) -> dict[str, Any]:
    """Постійна клавіатура з одним рядком; без `selective` — для всіх учасників групи."""
    return {
        "reply_markup": {
            "keyboard": [[{"text": button}]],
            "is_persistent": True,
            "resize_keyboard": True,
        }
    }
