"""Фейковий Messenger для BDD: запам'ятовує надіслане й віддає тесту (мережі нема)."""

from application.ports.messenger import (
    MessageEdit,
    MessengerUnavailable,
    OutgoingMessage,
    SentMessage,
)


class FakeMessenger:
    def __init__(self) -> None:
        self.sent: list[OutgoingMessage] = []
        self.edits: list[tuple[SentMessage, MessageEdit]] = []
        self.unavailable = False
        self.id_prefix = "m"

    async def send(self, message: OutgoingMessage) -> SentMessage:
        if self.unavailable:
            raise MessengerUnavailable("канал недоступний")
        self.sent.append(message)
        return SentMessage(id=f"{self.id_prefix}{len(self.sent)}")

    async def edit(self, sent: SentMessage, change: MessageEdit) -> None:
        if self.unavailable:
            raise MessengerUnavailable("канал недоступний")
        self.edits.append((sent, change))
