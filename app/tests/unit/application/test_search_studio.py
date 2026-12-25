"""Студія озвучення у видачі: рядок групи мови «Українською · Glass Moon», однаково на борді й у Telegram."""

from dataclasses import replace

from application.ports.searches import SearchRecord, SearchRow
from application.search import board_view, replies
from application.search.owned import Owned
from domain.releases.file_facts import AudioFacts, FileFacts
from tests.support.search_rows import checked, record


def with_tracks(*tracks: tuple[str, str | None], **values: str) -> SearchRow:
    """Перевірений файл з доріжками `(мова, назва)`."""
    audio = tuple(AudioFacts(language=lang, title=title) for lang, title in tracks)
    langs = " ".join(dict.fromkeys(lang for lang, _ in tracks))
    return replace(checked(langs=langs, **values), file=FileFacts(audio=audio))


def chat_headings(found: SearchRecord) -> list[str]:
    return [heading for heading, _ in replies.build_layout(found).groups]


def board_headings(found: SearchRecord) -> list[str]:
    view = board_view.view_of(
        found,
        status="ready",
        owned=Owned(streaming=frozenset(), downloads={}),
        on_tv=False,
    )
    return [group.heading for group in view.groups]


def test_studio_from_the_track_name_is_shown_in_the_chat_text() -> None:
    found = record(with_tracks(("ukr", "DVO - Chewey, Moon [Glass Moon]")))
    text, _ = replies.results(found)
    assert text.splitlines()[0] == "Українською · Glass Moon"


def test_plain_track_name_is_the_studio() -> None:
    text, _ = replies.results(record(with_tracks(("ukr", "Kachur"))))
    assert text.splitlines()[0] == "Українською · Kachur"


def test_several_tracks_in_the_language_list_all_studios_with_commas() -> None:
    found = record(
        with_tracks(
            ("ukr", "DVO - Chewey, Moon [Glass Moon]"),
            ("eng", "Original"),
            ("ukr", "Kachur"),
        )
    )
    text, _ = replies.results(found)
    assert text.splitlines()[0] == "Українською · Glass Moon, Kachur"


def test_same_studio_on_two_tracks_is_listed_once() -> None:
    found = record(with_tracks(("ukr", "Kachur"), ("ukr", "Kachur")))
    assert chat_headings(found) == ["Українською · Kachur"]


def test_board_and_chat_show_the_same_group_heading() -> None:
    found = record(with_tracks(("ukr", "DVO - Chewey, Moon [Glass Moon]")))
    assert board_headings(found) == chat_headings(found)
    assert board_headings(found) == ["Українською · Glass Moon"]


def test_long_studio_name_is_cut_with_an_ellipsis() -> None:
    found = record(with_tracks(("ukr", "x" * 100)))
    assert chat_headings(found) == ["Українською · " + "x" * 23 + "…"]
    assert board_headings(found) == chat_headings(found)
