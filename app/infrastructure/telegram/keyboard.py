"""Клавіатура під полем вводу: спільна для повідомлень бота й майстра `slate setup`."""

from typing import Any

from application.chat.commands import MAIN_BUTTONS


def reply_keyboard() -> dict[str, Any]:
    """Постійна клавіатура з одним рядком із двох кнопок; без `selective` — для всіх учасників групи."""
    return {
        "reply_markup": {
            "keyboard": [[{"text": button} for button in MAIN_BUTTONS]],
            "is_persistent": True,
            "resize_keyboard": True,
        }
    }
