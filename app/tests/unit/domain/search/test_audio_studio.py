"""Студія озвучення з назви аудіодоріжки: що вважаємо студією, а що технічною назвою."""

import pytest

from domain.search.studio import studio_of


def test_studio_in_square_brackets_after_the_voice_actors() -> None:
    assert studio_of("DVO - Chewey, Moon [Glass Moon]") == "Glass Moon"


def test_plain_name_is_the_studio() -> None:
    assert studio_of("Kachur") == "Kachur"


def test_studio_is_trimmed() -> None:
    assert studio_of("  Pronedra  ") == "Pronedra"


@pytest.mark.parametrize(
    "title",
    [
        "AC3 5.1",
        "Stereo",
        "оригінальна доріжка",
        "DTS-HD MA 7.1",
        "Dolby Digital 5.1",
        "TrueHD Atmos 7.1",
        "Original",
        "Ukrainian",
        "",
        "   ",
        None,
    ],
)
def test_technical_or_empty_title_has_no_studio(title: str | None) -> None:
    assert studio_of(title) is None


def test_voice_actors_without_a_studio_in_brackets_have_no_studio() -> None:
    assert studio_of("DVO - Chewey, Moon") is None
