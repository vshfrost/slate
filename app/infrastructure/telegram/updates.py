"""Вхід власного бота Telegram: getUpdates (long polling) → ті самі use case-и чату."""

import asyncio


class TelegramUpdates:
    async def run(self, stop: asyncio.Event) -> None:
        raise NotImplementedError
