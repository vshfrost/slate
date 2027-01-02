"""Кроки для wait_notice_*.feature: дії сповіщень листа очікування на борді й у Telegram — один повний застосунок, Telegram — фейк."""

import socket
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from starlette.testclient import TestClient

from application.chat.broadcast import Broadcast
from application.chat.use_cases import ChatPerson
from application.download.add import DOWNLOAD_JOB
from application.ports.messenger import Button, OutgoingMessage
from application.ports.searches import SearchRow
from application.ports.waitlist import Auto, Offer, WaitEntry
from application.search.replies import STREAM_MARK
from application.stream.run import STREAM_JOB
from application.waitlist import replies as waitlist_replies
from application.waitlist.check import WAIT_CHECK_JOB
from bootstrap.api import container_of, create_app
from bootstrap.container import Container
from bootstrap.settings import Settings
from tests.support.channels import board_events
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.jobs import snapshots
from tests.support.messenger import FakeMessenger
from tests.support.torrents import GB, FakeDownloads, FakeStreamer

scenarios(
    "features/wait_notice_actions.feature",
    "features/wait_notice_closed.feature",
    "features/wait_notice_channels.feature",
)

ENTRY = UUID(int=0x3001)
OFFER = UUID(int=0x4001)
NEWER_OFFER = UUID(int=0x4002)
PERSON = ChatPerson("2001", "Оля")
# Заголовки повідомлень Telegram за видом сповіщення.
TITLES = {
    "found": "зʼявилась роздача",
    "added": ": додано",
    "add_failed": ": не додано",
    "no_space": ": бракує місця",
}


@dataclass
class World:
    client: TestClient
    container: Container
    clock: FakeClock
    telegram: FakeMessenger
    broadcast: Broadcast
    entry: WaitEntry | None = None
    response: Any = None
    second: Any = None
    mark: int = 0  # скільки повідомлень Telegram було до натискання

    def call(self, function: Callable[[], Any]) -> Any:
        return self.client.portal.call(function)  # type: ignore[union-attr]


@pytest.fixture
def opened(
    monkeypatch: pytest.MonkeyPatch, database_url: str, clock: FakeClock
) -> Iterator[Callable[[bool], World]]:
    clients: list[TestClient] = []

    def open_board(telegram: bool) -> World:
        channel = FakeMessenger()
        monkeypatch.setattr(
            "bootstrap.container.TorrServer", lambda **_: FakeStreamer(clock)
        )
        monkeypatch.setattr(
            "bootstrap.container.QBittorrentDownloads", lambda **_: FakeDownloads()
        )
        monkeypatch.setattr("bootstrap.container.SystemClock", lambda: clock)
        monkeypatch.setattr(socket, "gethostname", lambda: "slate-box")
        extra: dict[str, Any] = {}
        if telegram:
            monkeypatch.setattr(
                "bootstrap.container.build_messenger", lambda *_: channel
            )
            extra = {
                "chat_channel": "telegram",
                "telegram_bot_token": SecretStr("123456:bot-token-for-bdd"),
                "telegram_chat_id": "-1001234567890",
            }
        settings = Settings(
            environment="test",
            database_url=SecretStr(database_url),
            lan_ip="192.168.1.20",
            **extra,
        )
        app = create_app(settings)
        client = TestClient(app, base_url="http://192.168.1.20:8000")
        client.__enter__()
        clients.append(client)
        container = container_of(app)
        broadcast = Broadcast(
            uow=container.unit_of_work,
            ids=SequentialIds(start=9000),
            clock=clock,
            delivery=container.delivery,
        )
        return World(client, container, clock, channel, broadcast)

    yield open_board
    for client in clients:
        client.__exit__(None, None, None)


@given("підключено борду й Telegram", target_fixture="world")
def board_and_telegram(opened: Callable[[bool], World]) -> World:
    return opened(True)


@given("підключено лише борду", target_fixture="world")
def only_board(opened: Callable[[bool], World]) -> World:
    return opened(False)


@given("Telegram недоступний")
def telegram_down(world: World) -> None:
    world.telegram.unavailable = True


@when("Telegram знову працює")
def telegram_up(world: World) -> None:
    world.telegram.unavailable = False


@when("доставку в Telegram повторено")
def redelivered(world: World) -> None:
    async def run() -> None:
        assert world.container.delivery is not None
        for event in reversed(await board_events(world.container.unit_of_work)):
            await world.container.delivery.attempt(event.id)

    world.call(run)


# --- записи листа й сповіщення ---


def _row() -> SearchRow:
    return SearchRow(
        title="Matrix.1999.1080p.WEB-DL",
        link="https://tracker.example/matrix",
        indexer="Toloka",
        size=8 * GB,
        seeders=50,
        res="1080p",
        source="web-dl",
        hdr="",
        ua=True,
        advice="🟢 стрім",
    )


def _entry(title: str, **changes: Any) -> WaitEntry:
    return WaitEntry(
        id=ENTRY,
        kind="movie",
        tmdb_id=603,
        ua=title,
        en=title,
        year=1999,
        season=None,
        added_at=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
        **changes,
    )


def _save_and_send(world: World, entry: WaitEntry, message: OutgoingMessage) -> None:
    world.entry = entry

    async def run() -> None:
        async with world.container.unit_of_work() as tx:
            await tx.waitlist.add(entry)
            await tx.commit()
        await world.broadcast.send(message)

    world.call(run)


@given(parsers.parse('у листі очікування знайдено "{title}"'))
@when(parsers.parse('у листі очікування знайдено "{title}"'))
def found(world: World, title: str) -> None:
    entry = _entry(title, offer=Offer(id=OFFER, rows=(_row(),)))
    message = waitlist_replies.offer(
        entry, OFFER.hex, (STREAM_MARK,), (f"{title} 1080p",)
    )
    _save_and_send(world, entry, message)


@given(parsers.parse('у листі очікування "{title}" додано автоматично'))
def added(world: World, title: str) -> None:
    auto = Auto(state="better", method="stream", quality="4K HDR10", others=1)
    entry = _entry(title, auto=auto)
    _save_and_send(world, entry, waitlist_replies.auto_added(entry, auto))


@given(parsers.parse('у листі очікування "{title}" не додано: "{reason}"'))
def failed(world: World, title: str, reason: str) -> None:
    entry = _entry(title, auto=Auto(state="error", error=reason))
    _save_and_send(world, entry, waitlist_replies.not_added(entry, reason))


@given(parsers.parse('у листі очікування "{title}" бракує місця: "{text}"'))
def no_space(world: World, title: str, text: str) -> None:
    entry = _entry(
        title, auto=Auto(state="waiting", no_space="https://tracker.example/4k")
    )
    _save_and_send(world, entry, waitlist_replies.no_space(entry, text))


@given(parsers.parse('з\'явилась новіша пропозиція для "{title}"'))
def newer_offer(world: World, title: str) -> None:
    assert world.entry is not None
    newer = replace(world.entry, offer=Offer(id=NEWER_OFFER, rows=(_row(),)))

    async def run() -> None:
        async with world.container.unit_of_work() as tx:
            await tx.waitlist.save(newer)
            await tx.commit()

    world.call(run)
    world.entry = newer


# --- натискання ---


def _notice(world: World, kind: str) -> dict[str, Any]:
    response = world.client.get("/board/notifications")
    assert response.status_code == 200, response.text
    items = [item for item in response.json()["items"] if item["kind"] == kind]
    assert items, f"сповіщення «{kind}» нема"
    item: dict[str, Any] = items[0]
    return item


# Дія за підписом: закрите сповіщення вже не пропонує кнопок, але екран, відкритий до відповіді, ще може її надіслати.
NAMES = {
    "Додати": "add",
    "Ще чекаємо": "keep",
    "Стежити далі": "follow",
    "Припинити стеження": "stop",
    "Повторити": "retry",
    "Змінити умови": "conditions",
}


def _board_press(world: World, label: str, kind: str) -> Any:
    item = _notice(world, kind)
    offered = {a["label"]: a["action"] for a in item.get("actions", [])}
    if item.get("resolved") is None:
        assert label in offered, f"у сповіщенні «{kind}» нема дії «{label}»: {item}"
    return world.client.post(
        f"/board/notifications/{item['id']}/actions/{offered.get(label, NAMES[label])}"
    )


def _telegram_button(world: World, label: str, kind: str) -> dict[str, object]:
    message = _telegram_message(world, kind)
    buttons = [b for row in message.buttons for b in row if b.text == label]
    assert buttons, f"у Telegram нема кнопки «{label}»: {message.buttons}"
    return _data(buttons[0])


def _data(button: Button) -> dict[str, object]:
    """Дані кнопки такі, як їх віддає адаптер Telegram боту."""
    return {"action": button.action.value, **button.args}


def _telegram_message(world: World, kind: str) -> OutgoingMessage:
    found_ = [m for m in world.telegram.sent if TITLES[kind] in m.title]
    assert found_, f"Telegram не отримав повідомлення «{kind}»"
    return found_[-1]


def _telegram_press(world: World, data: dict[str, object]) -> None:
    world.mark = len(world.telegram.sent)
    world.call(lambda: world.container.handle_chat_click.execute(PERSON, data))


@given(parsers.parse('на борді тиснуть "{label}" у сповіщенні "{kind}"'))
@when(parsers.parse('на борді тиснуть "{label}" у сповіщенні "{kind}"'))
def board_press(world: World, label: str, kind: str) -> None:
    world.response = _board_press(world, label, kind)


@when(parsers.parse('на борді двічі поспіль тиснуть "{label}" у сповіщенні "{kind}"'))
def board_twice(world: World, label: str, kind: str) -> None:
    world.response = _board_press(world, label, kind)
    world.second = _board_press(world, label, kind)


@given(parsers.parse('у Telegram тиснуть "{label}" у повідомленні "{kind}"'))
@when(parsers.parse('у Telegram тиснуть "{label}" у повідомленні "{kind}"'))
def telegram_press(world: World, label: str, kind: str) -> None:
    _telegram_press(world, _telegram_button(world, label, kind))


@when(
    parsers.parse('у Telegram двічі поспіль тиснуть "{label}" у повідомленні "{kind}"')
)
def telegram_twice(world: World, label: str, kind: str) -> None:
    data = _telegram_button(world, label, kind)
    _telegram_press(world, data)
    _telegram_press(world, data)


def _race(world: World, kind: str, board_label: str, telegram_label: str) -> None:
    """Обидва натискання йдуть одночасно з двох потоків: борда — HTTP, Telegram — обробник кнопки."""
    item = _notice(world, kind)
    actions = [a for a in item.get("actions", []) if a["label"] == board_label]
    assert actions, f"у сповіщенні «{kind}» нема дії «{board_label}»: {item}"
    url = f"/board/notifications/{item['id']}/actions/{actions[0]['action']}"
    data = _telegram_button(world, telegram_label, kind)
    with ThreadPoolExecutor(max_workers=2) as pool:
        board = pool.submit(world.client.post, url)
        chat = pool.submit(_telegram_press, world, data)
        world.response = board.result()
        chat.result()


@when("на борді й у Telegram одночасно тиснуть «Додати»")
def both_add(world: World) -> None:
    _race(world, "found", "Додати", "1")


@when("на борді й у Telegram одночасно тиснуть «Припинити стеження» і «Стежити далі»")
def both_stop_follow(world: World) -> None:
    _race(world, "added", "Припинити стеження", "Стежити далі")


# --- перевірки ---


@then(parsers.parse('у сповіщенні "{kind}" на борді дії: {labels}'))
def board_actions(world: World, kind: str, labels: str) -> None:
    expected = [label.strip().strip('"') for label in labels.split(",")]
    actions = _notice(world, kind).get("actions", [])
    assert [a["label"] for a in actions] == expected


@then(parsers.parse('у сповіщенні "{kind}" на борді дій нема'))
def board_no_actions(world: World, kind: str) -> None:
    item = _notice(world, kind)
    assert "actions" in item, item
    assert item["actions"] == []


@then(parsers.parse('сповіщення "{kind}" на борді містить "{text}"'))
def board_contains(world: World, kind: str, text: str) -> None:
    assert text in _notice(world, kind)["text"]


@then(parsers.parse('сповіщення "{kind}" на борді закрите: "{text}"'))
def board_closed(world: World, kind: str, text: str) -> None:
    item = _notice(world, kind)
    assert item.get("resolved"), item
    assert text in item["resolved"]
    assert item["actions"] == []


@then(parsers.parse('у Telegram повідомлення "{kind}" має кнопки: {labels}'))
def telegram_buttons(world: World, kind: str, labels: str) -> None:
    expected = [label.strip().strip('"') for label in labels.split(",")]
    message = _telegram_message(world, kind)
    assert [b.text for row in message.buttons for b in row] == expected


def _telegram_text(world: World, kind: str) -> str:
    """Текст повідомлення в Telegram зараз: надісланий або виправлений останньою правкою."""
    message = _telegram_message(world, kind)
    sent_id = f"m{world.telegram.sent.index(message) + 1}"
    text = message.text
    for sent, change in world.telegram.edits:
        if sent.id == sent_id and change.text is not None:
            text = change.text
    return text


@then(parsers.parse('у Telegram повідомлення "{kind}" містить "{text}"'))
@then(parsers.parse('у Telegram повідомлення "{kind}" показує "{text}"'))
def telegram_shows(world: World, kind: str, text: str) -> None:
    assert text in _telegram_text(world, kind)


@then(parsers.parse("Telegram отримав повідомлень: {count:d}"))
def telegram_count(world: World, count: int) -> None:
    assert len(world.telegram.sent) == count


@then(parsers.parse('Telegram відповів: "{text}"'))
def telegram_replied(world: World, text: str) -> None:
    replies = [m.text for m in world.telegram.sent[world.mark :]]
    assert any(text in reply for reply in replies), replies


@then(parsers.parse('відповідь дії "{status}"'))
def answer_is(world: World, status: str) -> None:
    assert world.response.status_code == 200, world.response.text
    assert world.response.json()["status"] == status


@then(parsers.parse('друга відповідь дії "{status}"'))
def second_answer_is(world: World, status: str) -> None:
    assert world.second.status_code == 200, world.second.text
    assert world.second.json()["status"] == status


@then(parsers.parse('у відповіді є "{text}"'))
def answer_has(world: World, text: str) -> None:
    assert text in world.response.json()["text"]


def _jobs(world: World, kind: str) -> int:
    found_ = world.client.portal.call(  # type: ignore[union-attr]
        lambda: snapshots(world.container.engine)
    )
    return sum(1 for job in found_ if job.kind == kind)


@then(parsers.parse("поставлено задач стріму: {count:d}"))
def stream_jobs(world: World, count: int) -> None:
    assert _jobs(world, STREAM_JOB) + _jobs(world, DOWNLOAD_JOB) == count


@then(parsers.parse("поставлено перевірок листа: {count:d}"))
def check_jobs(world: World, count: int) -> None:
    assert _jobs(world, WAIT_CHECK_JOB) == count


@then(parsers.parse('джерело задачі стріму — "{channel}"'))
def stream_source(world: World, channel: str) -> None:
    payload = world.client.portal.call(  # type: ignore[union-attr]
        lambda: world.container.job_queue.newest(STREAM_JOB)
    )
    assert payload is not None
    assert payload.get("channel") == channel


def _entry_now(world: World) -> WaitEntry | None:
    async def read() -> WaitEntry | None:
        async with world.container.unit_of_work() as tx:
            return await tx.waitlist.get(ENTRY)

    result: WaitEntry | None = world.call(read)
    return result


@then(parsers.parse('запис "{title}" знову чекає'))
def entry_kept(world: World, title: str) -> None:
    entry = _entry_now(world)
    assert entry is not None
    assert entry.offer is not None
    assert entry.offer.kept


@then(parsers.parse('запис "{title}" є в листі'))
def entry_present(world: World, title: str) -> None:
    assert _entry_now(world) is not None


@then(parsers.parse('запису "{title}" в листі нема'))
def entry_absent(world: World, title: str) -> None:
    assert _entry_now(world) is None


@then(parsers.parse('вирішено рівно одну дію сповіщення "{kind}"'))
def one_action_won(world: World, kind: str) -> None:
    item = _notice(world, kind)
    assert item.get("resolved"), item
    gone = _entry_now(world) is None
    assert ("припинено" in item["resolved"]) == gone, item
    assert ("Стежимо далі" in item["resolved"]) == (not gone), item
