import pytest

from domain.works.genres import MAIN_GENRES, exact_genre, main_genres


@pytest.mark.parametrize("name", ["science fiction film", "Science-Fiction", "sci-fi"])
def test_science_fiction_spellings_are_one_exact_genre(name: str) -> None:
    assert exact_genre(name) == "Science Fiction"


@pytest.mark.parametrize(
    ("name", "exact"),
    [
        ("children's", "Children"),
        ("history", "History"),
        ("musical", "Music"),
        ("romantic", "Romance"),
        ("biographical", "Biography"),
        ("animated", "Animation"),
        ("sport", "Sports"),
        ("comedic", "Comedy"),
    ],
)
def test_the_same_notion_written_differently_is_one_exact_genre(
    name: str, exact: str
) -> None:
    assert exact_genre(name) == exact


def test_film_and_television_series_endings_are_dropped() -> None:
    assert exact_genre("drama film") == "Drama"
    assert exact_genre("Drama television series") == "Drama"


def test_spaces_around_the_name_are_dropped() -> None:
    assert exact_genre("  Drama  ") == "Drama"


def test_the_table_ignores_case() -> None:
    assert exact_genre("SCI-FI") == "Science Fiction"


def test_a_name_without_a_match_keeps_the_source_spelling_with_a_capital_letter() -> (
    None
):
    assert exact_genre("crime thriller film") == "Crime thriller"
    assert exact_genre("film based on a literary work") == (
        "Film based on a literary work"
    )


def test_an_empty_name_is_no_genre() -> None:
    assert exact_genre("   ") is None


def test_dark_comedy_and_comedy_are_different_exact_genres() -> None:
    assert exact_genre("Dark Comedy") == "Dark Comedy"
    assert exact_genre("Comedy") == "Comedy"
    assert exact_genre("Dark Comedy") != exact_genre("Comedy")


def test_dark_comedy_belongs_to_comedy() -> None:
    assert main_genres("Dark Comedy") == ("Comedy",)


def test_crime_thriller_is_found_by_crime_and_by_thriller() -> None:
    assert main_genres("Crime thriller") == ("Crime", "Thriller")


def test_romantic_comedy_is_romance_and_comedy() -> None:
    assert main_genres("Romantic comedy") == ("Comedy", "Romance")


def test_a_genre_without_a_main_one_has_none() -> None:
    assert main_genres("Film based on a literary work") == ()


def test_main_genres_are_compared_by_whole_words() -> None:
    assert main_genres("Warlock") == ()
    assert main_genres("Anti-war") == ("War",)


def test_main_genres_ignore_case() -> None:
    assert main_genres("SPY thriller") == ("Thriller",)


@pytest.mark.parametrize(
    ("exact", "main"),
    [
        ("Martial arts", "Action"),
        ("Road movie", "Adventure"),
        ("Cartoon", "Animation"),
        ("Anime", "Anime"),
        ("Biopic", "Biography"),
        ("Satire", "Comedy"),
        ("Heist", "Crime"),
        ("Docudrama", "Documentary"),
        ("Melodrama", "Drama"),
        ("Family", "Family"),
        ("Fairy tale", "Fantasy"),
        ("Period", "History"),
        ("Zombie", "Horror"),
        ("Musical", "Music"),
        ("Whodunit", "Mystery"),
        ("Cyberpunk", "Science Fiction"),
        ("Space opera", "Science Fiction"),
        ("Sports", "Sports"),
        ("Espionage", "Thriller"),
        ("War", "War"),
        ("Western", "Western"),
        ("Children", "Children"),
    ],
)
def test_words_of_the_table_belong_to_their_main_genre(exact: str, main: str) -> None:
    assert main in main_genres(exact)


def test_docudrama_belongs_to_documentary_and_drama() -> None:
    assert main_genres("Docudrama") == ("Documentary", "Drama")


def test_main_genres_are_the_twenty_two_of_the_table_by_alphabet() -> None:
    assert MAIN_GENRES == (
        "Action",
        "Adventure",
        "Animation",
        "Anime",
        "Biography",
        "Children",
        "Comedy",
        "Crime",
        "Documentary",
        "Drama",
        "Family",
        "Fantasy",
        "History",
        "Horror",
        "Music",
        "Mystery",
        "Romance",
        "Science Fiction",
        "Sports",
        "Thriller",
        "War",
        "Western",
    )
