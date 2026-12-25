"""«Найкраще для скачування» у видачі чату: лише коли роздачі нема в групах, і підпис вміщується в ліміт."""

from dataclasses import replace

from application.ports.searches import SearchRow
from application.search import replies
from tests.unit.application.test_search_space_line import GB, record, row

BEST = "найкраще для скачування"
LIMIT = 1024  # підпис фото в Telegram


def slow(**values: object) -> SearchRow:
    """Така сама за якістю, як ▶️, але з порадою «скачати»: у групу не потрапляє."""
    return row(advice="🔵 скачати ~5 год", **values)  # type: ignore[arg-type]


def test_best_download_outside_the_groups_is_a_numbered_line_with_a_button() -> None:
    text, keyboard = replies.results(record(row(), slow()))
    assert text == (f"Українською\n1. 1080p · ▶️ стрім\n\n2. 1080p · ⬇️ {BEST}")
    assert [b.text for line in keyboard for b in line] == ["1", "2", "⏳ Чекати"]
    assert keyboard[0][1].args == {"search": record().id.hex, "n": 2}


def test_best_download_already_in_a_group_is_not_repeated() -> None:
    text, _ = replies.results(record(slow(res="2160p", hdr="HDR10")))
    assert BEST not in text
    assert "⬇️ скачати" in text


def test_best_download_counts_the_remainder_not_only_the_limit() -> None:
    fits = slow(size=9)
    too_big = slow(res="2160p", hdr="HDR10", size=25)
    text, keyboard = replies.results(record(row(), fits, too_big, left=20 * GB))
    assert f"2. 1080p · ⬇️ {BEST}" in text
    assert "4K HDR10 · ⬇️" not in text
    assert [b.text for line in keyboard for b in line] == ["1", "2", "⏳ Чекати"]


def test_caption_with_the_best_download_line_fits_the_telegram_limit() -> None:
    long = "x" * 500
    found = record(
        replace(row(langs="ukr"), title=f"Dune {long}", doubt=True),
        replace(row(langs="eng"), title=f"Dune {long}", doubt=True),
        replace(slow(langs="ukr"), title=f"Dune {long}", doubt=True),
    )
    text, _ = replies.results(found)
    assert BEST in text
    assert len(replies.results_title(found)) + len(text) <= LIMIT
