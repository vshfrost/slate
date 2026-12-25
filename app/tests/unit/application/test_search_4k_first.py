"""Відповідь: перша 4K іде одразу, краща правиться потім; без 4K рядка «4K для стріму нема» нема."""

from application.search import replies
from tests.support.search_rows import checked, pending, record


def test_first_4k_is_shown_while_the_rest_is_still_checking() -> None:
    found = record(
        checked(res="2160p", hdr="HDR10"), pending(res="2160p", hdr="Dolby Vision")
    )
    text, keyboard = replies.results(found)
    assert text == "Українською\n1. 4K HDR10 · ▶️ стрім\n\n⏳ Перевірка триває"
    assert [b.text for line in keyboard for b in line] == ["1", "⏳ Чекати"]


def test_better_4k_replaces_the_pick_in_the_same_group() -> None:
    first = checked(res="2160p", hdr="HDR10")
    better = checked(res="2160p", hdr="Dolby Vision", langs="ukr")
    text, _ = replies.results(record(first, better))
    assert text == "Українською\n1. 4K Dolby Vision · ▶️ стрім"


def test_language_without_any_4k_has_no_line() -> None:
    text, _ = replies.results(record(checked(res="1080p")))
    assert text == "Українською\n1. 1080p · ▶️ стрім"
