"""Спільне для списку `/now`, карток тайтлів і питань про видалення: rich-вигляд Telegram."""

from application.ports.messenger import (
    BlockKind,
    Button,
    CardBlock,
    MessageEdit,
    OutgoingMessage,
)
from domain.identity.access import Action

TITLE = "🍿 Що є"
# Ознака кнопок цього вигляду: кнопки старого `/now` (номери, «🗑 N») її не мають і не діють.
VIEW = 2
STALE_BUTTON = "Кнопка застаріла"
BACK = "← До списку"


def args(**data: str | int) -> dict[str, str | int]:
    """Дані кнопки `/now`: сама ознака вигляду й те, що передано."""
    return {**data, "v": VIEW}


def back_button(page: int) -> Button:
    return Button(BACK, Action.NOW, args(p=page))


def paragraph(text: str) -> CardBlock:
    return CardBlock(BlockKind.TEXT, text)


def row(*buttons: Button) -> CardBlock:
    return CardBlock(BlockKind.BUTTONS, buttons=buttons)


def rich(
    title: str, blocks: tuple[CardBlock, ...], *, local: bool = True
) -> OutgoingMessage:
    """Картка з блоків; `text` і `buttons` — те саме для каналів без rich-вигляду."""
    lines: list[str] = []
    rows: list[tuple[Button, ...]] = []
    for block in blocks:
        if block.kind is BlockKind.TEXT:
            lines.append(block.text)
        elif block.kind is BlockKind.TABLE:
            lines += [
                f"{b.text}\n{b.note}" if b.note else b.text for b in block.buttons
            ]
            rows += [(b,) for b in block.buttons]
        else:
            rows.append(block.buttons)
    return OutgoingMessage(
        title=title,
        text="\n".join(lines),
        buttons=tuple(rows),
        local=local,
        card=blocks,
    )


def message(text: str) -> OutgoingMessage:
    return rich(TITLE, (paragraph(text),), local=False)


def edit(text: str) -> MessageEdit:
    return MessageEdit(title=TITLE, text=text, card=(paragraph(text),))
