"""Картка пошуку: rich-повідомлення Telegram (`sendRichMessage`) з постером, назвою й кнопками за мовами.

Вигляд погоджено на справжніх повідомленнях; тіло запиту й правки (`rich_message` з `html` і `media`) —
це єдине місце, де slate знає форму Bot API для нього.
"""

import html
from typing import Any

from application.ports.messenger import BlockKind, CardBlock

POSTER_ID = "poster"
TITLE_LIMIT = 300
NAME_LIMIT = 64
ELLIPSIS = "…"

type Blocks = list[
    dict[str, Any]
]  # блоки в стані повідомлення: кнопки вже з ключами callback_data


def serialize(blocks: tuple[CardBlock, ...], callbacks: dict[int, list[str]]) -> Blocks:
    """Блоки для стану повідомлення; `callbacks[i]` — ключі кнопок i-го блоку."""
    return [
        {
            "kind": block.kind.value,
            "text": block.text,
            "buttons": [
                {
                    "text": b.text,
                    "callback_data": key,
                    "primary": b.primary,
                    "link": b.link,
                    "note": b.note,
                }
                for b, key in zip(block.buttons, callbacks.get(i, []), strict=True)
            ],
        }
        for i, block in enumerate(blocks)
    ]


def render(
    title: str, blocks: Blocks, mention: dict[str, Any] | None, *, poster: bool
) -> str:
    """HTML картки; рядка `slate · info` нема."""
    lines: list[str] = []
    if poster:
        lines.append(f'<img src="tg://photo?id={POSTER_ID}"/>')
    if mention:
        name = html.escape(_cut(mention["name"], NAME_LIMIT), quote=False)
        lines.append(f'<p><a href="tg://user?id={mention["id"]}">{name}</a></p>')
    lines.append(f"<h3>{html.escape(_cut(title, TITLE_LIMIT), quote=False)}</h3>")
    for block in blocks:
        kind = BlockKind(block["kind"])
        if kind is BlockKind.HEADING:
            lines.append(f"<h5>{html.escape(block['text'], quote=False)}</h5>")
        elif kind is BlockKind.TEXT:
            lines.append(f"<p>{html.escape(block['text'], quote=False)}</p>")
        elif kind is BlockKind.TABLE:
            lines += _table(block["buttons"])
        else:
            lines += _row(block["buttons"])
    return "\n".join(lines)


def body(rendered: str, *, poster: bool) -> dict[str, Any]:
    media = [
        {"id": POSTER_ID, "media": {"type": "photo", "media": f"attach://{POSTER_ID}"}}
    ]
    rich: dict[str, Any] = {"html": rendered}
    if poster:
        rich["media"] = media
    return {"rich_message": rich}


def _row(buttons: list[dict[str, Any]]) -> list[str]:
    return [
        "<tg-button-row>",
        *(_button(b) for b in buttons),
        "</tg-button-row>",
    ]


def _table(buttons: list[dict[str, Any]]) -> list[str]:
    """Один стовпець із рамками: кнопка на клітинку, довга назва переноситься, під нею опис."""
    return [
        "<table bordered>",
        *(f"<tr><td>{_button(b)}{_note(b)}</td></tr>" for b in buttons),
        "</table>",
    ]


def _note(button: dict[str, Any]) -> str:
    """Опис клітинки другим рядком; у стані повідомлень, надісланих до оновлення, його нема."""
    note = button.get("note", "")
    return f"<br>{html.escape(note, quote=False)}" if note else ""


def _button(button: dict[str, Any]) -> str:
    # Ключа `link` нема в стані повідомлень, надісланих до оновлення.
    style = ""
    if button["primary"]:
        style = ' style="primary"'
    elif button.get("link"):
        style = ' style="link"'
    text = html.escape(button["text"], quote=False)
    key = html.escape(button["callback_data"])
    return f'<tg-button type="callback_data"{style} data="{key}">{text}</tg-button>'


def _cut(text: str, size: int) -> str:
    return text if len(text) <= size else text[: max(size - 1, 0)] + ELLIPSIS
