"""Відповідь: «4K для стріму нема» у групі мови, коли всі 4K перевірено."""

from application.search import replies
from tests.support.search_rows import TOO_SLOW, checked, pending, record

NO_4K = "4K для стріму нема"


def test_no_4k_stream_after_all_4k_checked_shows_1080p_stream_and_4k_download() -> None:
    found = record(
        checked(res="1080p"),
        checked(res="2160p", hdr="Dolby Vision", advice=TOO_SLOW),
    )
    text, _ = replies.results(found)
    assert text == (
        "Українською\n"
        "1. 1080p · ▶️ стрім\n"
        "2. 4K Dolby Vision · ⬇️ скачати\n"
        "4K для стріму нема"
    )


def test_no_4k_stream_is_said_with_1080p_stream_alone() -> None:
    found = record(checked(res="1080p"), checked(res="2160p", advice=TOO_SLOW))
    text, _ = replies.results(found)
    assert text.splitlines()[-1] == NO_4K
    assert "▶️" in text


def test_unchecked_4k_keeps_the_line_back() -> None:
    found = record(
        checked(res="1080p"),
        checked(res="2160p", advice=TOO_SLOW),
        pending(),
    )
    text, _ = replies.results(found)
    assert NO_4K not in text


def test_4k_stream_has_no_such_line() -> None:
    found = record(checked(res="2160p"), checked(res="1080p"))
    text, _ = replies.results(found)
    assert NO_4K not in text


def test_the_line_is_per_language() -> None:
    found = record(
        checked(res="2160p", langs="ukr"),
        checked(res="1080p", langs="eng"),
        checked(res="2160p", langs="eng", advice=TOO_SLOW),
        languages=("uk", "en"),
    )
    text, _ = replies.results(found)
    assert text == (
        "Українською\n"
        "1. 4K · ▶️ стрім\n"
        "\n"
        "Англійською\n"
        "2. 1080p · ▶️ стрім\n"
        "3. 4K · ⬇️ скачати\n"
        "4K для стріму нема"
    )
