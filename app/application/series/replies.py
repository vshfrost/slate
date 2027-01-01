"""Тексти про неповні серіали."""

from collections.abc import Iterable, Sequence
from datetime import time, tzinfo
from uuid import UUID

from application.ports.messenger import Button, OutgoingMessage
from application.ports.series import SeriesWatch
from domain.identity.access import Action

TITLE = "📺 Серіали"
EMPTY = "Жодного серіалу для оновлення."
GONE = "Цього серіалу вже нема в списку."
CLOSED = "Питання вже закрите: на нього відповіли."
# Ліміт клавіатури: до 5 рядків по 3 кнопки.
_BUTTONS, _PER_ROW = 15, 3
# Список мусить уміститися в 4096 знаків Telegram.
_ROWS, _NAME = 40, 60


def watching(have: int, total: int, times: Sequence[time]) -> str:
    at = [f"{t:%H:%M}" for t in sorted(times)]
    when = f"{', '.join(at[:-1])} і {at[-1]}" if len(at) > 1 else at[0]
    return f"📺 серіал неповний ({have} з {total}), оновлюватиму о {when}."


def not_updatable(have: int, total: int) -> str:
    return (
        f"📺 серіал неповний ({have} з {total}), але оновлювати не можу: "
        "нема лінку на .torrent топіка."
    )


REPLACED_OFF = " Стеження за сезоном вимкнено: нова роздача не оновлюється."


def complete(have: int, total: int) -> str:
    return f"📺 серіал повний ({have} з {total}), оновлювати нічого."


def unknown(have: int | None) -> str:
    return (
        f"📺 схоже на серіал ({have or 0} серій), але не знаю, скільки має бути — "
        "оновлювати не буду."
    )


def _runs(numbers: Sequence[int]) -> list[tuple[int, int]]:
    """Безперервні відрізки впорядкованих номерів: `[3, 4, 7]` → `[(3, 4), (7, 7)]`."""
    runs: list[tuple[int, int]] = []
    for number in numbers:
        if runs and number == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], number)
        else:
            runs.append((number, number))
    return runs


def episodes_headline(season: int, episodes: Iterable[int]) -> str:
    """«Сезон 2, нова серія 7», «нові серії 5–6», «нові серії 3, 7 та 10»: стискаються лише безперервні."""
    numbers = sorted(set(episodes))
    parts = [f"{a}–{b}" if a != b else str(a) for a, b in _runs(numbers)]
    listed = f"{', '.join(parts[:-1])} та {parts[-1]}" if len(parts) > 1 else parts[0]
    noun = "нова серія" if len(numbers) == 1 else "нові серії"
    return f"Сезон {season}, {noun} {listed}"


def new_episodes(season: int, episodes: Iterable[int], have: int, total: int) -> str:
    headline = episodes_headline(season, episodes)
    if have >= total:
        return f"📺 {headline}, серіал повний ({have} з {total})"
    return f"📺 {headline} (тепер {have} з {total})"


def new_episodes_unnamed(added: int, have: int, total: int) -> str:
    """Коли старий список файлів прочитати не вдалося й номерів нема."""
    if have >= total:
        return f"📺 +{added} нові серії, серіал повний ({have} з {total})"
    return f"📺 +{added} нові серії (тепер {have} з {total})"


def _name(watch: SeriesWatch) -> str:
    return f"{watch.name[:_NAME]} · S{watch.season:02d}"


def _row(number: int, watch: SeriesWatch, zone: tzinfo) -> str:
    parts = [f"{number}. {_name(watch)} — {watch.have} з {watch.total}"]
    if watch.fresh:
        parts.append(f"🆕 +{len(watch.fresh)}")
    if watch.dead_at is not None:
        parts.append(f"❗ з {watch.dead_at.astimezone(zone):%d.%m}")
    if watch.checked_at is not None:
        parts.append(f"перевірено {watch.checked_at.astimezone(zone):%d.%m %H:%M}")
    return " · ".join(parts)


def listing(
    watches: Sequence[SeriesWatch], zone: tzinfo, *, admin: bool
) -> OutgoingMessage:
    if not watches:
        return OutgoingMessage(title=TITLE, text=EMPTY, local=True)
    rows = [_row(n, w, zone) for n, w in enumerate(watches[:_ROWS], 1)]
    if len(watches) > _ROWS:
        rows.append(f"…і ще {len(watches) - _ROWS}")
    buttons = [
        Button(f"✖ {n}", Action.UNWATCH, {"w": w.id.hex})
        for n, w in enumerate(watches[:_BUTTONS], 1)
    ]
    if admin:
        rows.append("✖ — перестати стежити (роздача лишиться на стрімі)")
    return OutgoingMessage(
        title=TITLE,
        text="\n".join(rows),
        buttons=tuple(
            tuple(buttons[i : i + _PER_ROW]) for i in range(0, len(buttons), _PER_ROW)
        )
        if admin
        else (),
        local=True,
    )


def unwatched(watch: SeriesWatch) -> OutgoingMessage:
    return OutgoingMessage(
        title=TITLE,
        text=f"Більше не стежу: {_name(watch)}. Роздача лишилась на стрімі.",
    )


def stale_question(watch: SeriesWatch, question: UUID) -> OutgoingMessage:
    """Питання про роздачу, що 30 днів не оновлюється: без відповіді нічого не видаляється."""
    args = {"w": watch.id.hex, "q": question.hex}
    return OutgoingMessage(
        title=_name(watch),
        text=(
            f"❗ Роздача серіалу не оновлювалась понад 30 днів ({watch.have} з {watch.total}). "
            "Серії лишаються доступними. Що робити?"
        ),
        buttons=(
            (Button("Стежити далі", Action.STALE_KEEP, args),),
            (Button("Припинити стеження", Action.STALE_STOP, args),),
            (Button("Знайти іншу роздачу", Action.STALE_FIND, args),),
        ),
    )


def following(watch: SeriesWatch) -> OutgoingMessage:
    return OutgoingMessage(
        title=TITLE,
        text=f"Стежу далі: {_name(watch)}. Наступне питання не раніше ніж через 30 днів без змін.",
    )


def find_other(watch: SeriesWatch) -> OutgoingMessage:
    return OutgoingMessage(
        title=TITLE,
        text=(
            f"Питання закрите. Шукай іншу роздачу: /find {watch.name}. "
            "Ця лишається, доки не додаси нову."
        ),
    )
