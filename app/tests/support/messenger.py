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
        self._by_id: dict[str, OutgoingMessage] = {}
        self.edits: list[tuple[SentMessage, MessageEdit]] = []
        self.questions: list[str] = []
        self.unavailable = False
        self.id_prefix = "m"

    async def send(self, message: OutgoingMessage) -> SentMessage:
        if self.unavailable:
            raise MessengerUnavailable("канал недоступний")
        self.sent.append(message)
        sent = SentMessage(id=f"{self.id_prefix}{len(self.sent)}")
        self._by_id[sent.id] = message
        return sent

    async def ask(self, message: OutgoingMessage, *, reply_to: str | None) -> str:
        """Запитання з полем відповіді: повертає id, на який людина відповідає."""
        question = await self.send(message)
        self.questions.append(question.id)
        return question.id

    async def edit(self, sent: SentMessage, change: MessageEdit) -> None:
        if self.unavailable:
            raise MessengerUnavailable("канал недоступний")
        original = self._by_id.get(sent.id)
        if original is not None and original.keyboard_button is not None:
            # Telegram не править повідомлення з кнопкою під полем вводу.
            raise MessengerUnavailable("повідомлення з постійною кнопкою не правиться")
        self.edits.append((sent, change))
