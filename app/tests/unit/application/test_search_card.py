"""Картка видачі для Telegram: за кожною мовою її кнопки, а не номери внизу."""

from dataclasses import replace

from application.ports.messenger import BlockKind, Button, CardBlock
from application.ports.searches import SearchRecord, SearchRow
from application.search import replies
from domain.identity.access import Action
from tests.support.search_rows import GB, TOO_FEW, TOO_SLOW, checked, pending, record

SEARCH = record().id.hex
WAIT = Button("⏳ Чекати", Action.WAIT, {"search": SEARCH})
OR = CardBlock(BlockKind.HEADING, "Або")
WAITING = CardBlock(BlockKind.BUTTONS, buttons=(WAIT,))
UKRAINIAN = CardBlock(BlockKind.HEADING, "Українською")
RUSSIAN = CardBlock(BlockKind.HEADING, "Російською")


def stream(n: int, text: str = "4K · ▶️ стрім") -> Button:
    return Button(text, Action.STREAM, {"search": SEARCH, "n": n}, primary=True)


def download(n: int, text: str) -> Button:
    return Button(text, Action.DOWNLOAD, {"search": SEARCH, "n": n})


def row_of(buttons: tuple[Button, ...]) -> CardBlock:
    return CardBlock(BlockKind.BUTTONS, buttons=buttons)


def text_of(text: str) -> CardBlock:
    return CardBlock(BlockKind.TEXT, text)


def sized(row: SearchRow, size: float, *, fits: bool = True) -> SearchRow:
    return replace(row, size=int(size * GB), on_disk=fits)


def test_a_language_with_one_action_has_one_button_without_a_number() -> None:
    card = replies.results_card(record(checked(res="2160p")))
    assert card == (UKRAINIAN, row_of((stream(1),)), OR, WAITING)


def test_a_language_with_stream_and_download_has_two_buttons_in_one_row() -> None:
    found = record(
        checked(res="2160p"),
        sized(checked(res="2160p", hdr="Dolby Vision", advice="🟢 скачати"), 66.3),
    )
    card = replies.results_card(found)
    assert card == (
        UKRAINIAN,
        row_of((stream(1), download(2, "4K DV · ⬇️ 66 ГБ"))),
        OR,
        WAITING,
    )


def test_a_download_button_shows_one_decimal_for_a_small_size() -> None:
    found = record(
        checked(res="1080p"),
        sized(checked(res="2160p", advice=TOO_SLOW), 4.5),
    )
    card = replies.results_card(found)
    texts = [b.text for b in card[1].buttons]
    assert texts == ["1080p · ▶️ стрім", "4K · ⬇️ 4,5 ГБ"]


def test_a_language_without_stream_has_only_the_download_button() -> None:
    found = record(sized(checked(res="2160p", advice=TOO_SLOW), 30))
    card = replies.results_card(found)
    assert card == (
        UKRAINIAN,
        row_of((download(1, "4K · ⬇️ 30 ГБ"),)),
        text_of("4K для стріму нема"),
        OR,
        WAITING,
    )


def test_every_language_has_its_own_heading_and_buttons() -> None:
    found = record(
        checked(res="2160p", langs="ukr"),
        checked(res="2160p", langs="rus"),
        languages=("uk", "ru"),
    )
    card = replies.results_card(found)
    assert card == (
        UKRAINIAN,
        row_of((stream(1),)),
        RUSSIAN,
        row_of((stream(2),)),
        OR,
        WAITING,
    )


def test_a_better_download_that_does_not_fit_is_said_under_the_button() -> None:
    found = replace(
        record(
            checked(res="1080p", hdr="HDR10"),
            sized(
                checked(
                    res="2160p",
                    hdr="Dolby Vision",
                    advice="🔴 не брати (не влізе)",
                ),
                66.3,
                fits=False,
            ),
        ),
        space_left=20 * GB,
    )
    card = replies.results_card(found)
    assert card == (
        UKRAINIAN,
        row_of((stream(1, "1080p HDR10 · ▶️ стрім"),)),
        text_of("Є 4K Dolby Vision, 66,3 ГБ — бракує місця: лишилося 20 ГБ"),
        OR,
        WAITING,
    )


def test_without_buttons_the_language_has_its_name_and_the_space_text() -> None:
    found = replace(
        record(
            sized(
                checked(
                    res="2160p",
                    hdr="Dolby Vision",
                    advice="🔴 не брати (не влізе)",
                ),
                66.3,
                fits=False,
            ),
        ),
        space_left=20 * GB,
    )
    card = replies.results_card(found)
    assert card == (
        UKRAINIAN,
        text_of("Є 4K Dolby Vision, 66,3 ГБ — бракує місця: лишилося 20 ГБ"),
        OR,
        WAITING,
    )


def test_a_stream_without_4k_says_so_under_the_button() -> None:
    found = record(checked(res="1080p"), checked(res="2160p", advice=TOO_FEW))
    card = replies.results_card(found)
    assert card[0:2] == (UKRAINIAN, row_of((stream(1, "1080p · ▶️ стрім"),)))
    assert text_of("4K для стріму нема") in card


def test_a_card_with_a_language_has_the_or_heading_before_waiting() -> None:
    card = replies.results_card(record(checked(res="2160p")))
    assert card[-2:] == (OR, WAITING)


def test_nothing_found_has_the_reason_and_waiting_without_the_or_heading() -> None:
    card = replies.results_card(record())
    assert card == (text_of("Нічого не знайдено."), WAITING)


def test_the_best_download_outside_the_groups_has_its_own_heading_and_button() -> None:
    found = record(
        checked(res="1080p", langs="ukr"),
        sized(
            checked(res="2160p", hdr="Dolby Vision", advice="🟢 скачати", langs="eng"),
            30,
        ),
        languages=("uk",),
    )
    card = replies.results_card(found)
    assert CardBlock(BlockKind.HEADING, "Найкраще для скачування") in card
    assert row_of((download(2, "4K DV · ⬇️ 30 ГБ"),)) in card
    assert card.index(CardBlock(BlockKind.HEADING, "Найкраще для скачування")) < (
        card.index(OR)
    )


def test_doubtful_names_trailers_warnings_and_checking_stay_text() -> None:
    long = "Dune Part Two 2024 2160p WEB-DL Ukr Eng 5.1 HDR10 Plus Dolby Atmos"
    found = replace(
        record(
            replace(checked(res="2160p", title=long), doubt=True),
            pending(),
        ),
        trailers=2,
        notes=("другою мовою не перевірено",),
    )
    card = replies.results_card(found)
    assert text_of(f"▶️ {long}") in card
    assert text_of("трейлери: 2") in card
    assert text_of("⚠️ другою мовою не перевірено") in card
    assert text_of("⏳ Перевірка триває") in card


def test_a_doubtful_best_download_has_its_name_under_the_button() -> None:
    best = checked(res="2160p", advice=TOO_SLOW, langs="eng", title="Dune 2021 2160p")
    found = record(
        checked(res="1080p", langs="ukr"),
        replace(best, doubt=True),
        languages=("uk",),
    )
    card = replies.results_card(found)
    heading = card.index(CardBlock(BlockKind.HEADING, "Найкраще для скачування"))
    assert card[heading + 1 : heading + 3] == (
        row_of((download(2, "4K · ⬇️ 10 ГБ"),)),
        text_of("⬇️ Dune 2021 2160p"),
    )


def test_every_card_button_does_what_its_number_did() -> None:
    found = record(
        checked(res="1080p"),
        sized(checked(res="2160p", advice=TOO_SLOW), 30),
    )
    card = replies.results_card(found)
    _, keyboard = replies.results(found)
    numbers = [b for row in keyboard for b in row if b.action is not Action.WAIT]
    buttons = [
        b for block in card for b in block.buttons if b.action is not Action.WAIT
    ]
    assert [(b.action, dict(b.args)) for b in buttons] == [
        (b.action, dict(b.args)) for b in numbers
    ]


def test_the_waiting_button_is_neutral_and_does_what_it_did() -> None:
    card = replies.results_card(record(checked(res="2160p")))
    (wait,) = card[-1].buttons
    assert (wait.action, dict(wait.args), wait.primary) == (
        Action.WAIT,
        {"search": SEARCH},
        False,
    )


def test_only_the_stream_button_is_blue() -> None:
    found = record(
        checked(res="1080p"),
        sized(checked(res="2160p", advice=TOO_SLOW), 30),
    )
    card: tuple[CardBlock, ...] = replies.results_card(found)
    blue = [b.action for block in card for b in block.buttons if b.primary]
    assert blue == [Action.STREAM]


def test_results_keep_the_old_text_and_numbers_for_the_board_and_other_channels() -> (
    None
):
    found: SearchRecord = record(checked(res="2160p"))
    text, keyboard = replies.results(found)
    assert text == "Українською\n1. 4K · ▶️ стрім"
    assert [b.text for row in keyboard for b in row] == ["1", "⏳ Чекати"]
