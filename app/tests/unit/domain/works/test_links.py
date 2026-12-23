from domain.works.links import tmdb_url


def test_movie_with_id_opens_its_page_in_ukrainian() -> None:
    assert (
        tmdb_url("movie", 438631, "Дюна")
        == "https://www.themoviedb.org/movie/438631?language=uk-UA"
    )


def test_series_with_id_opens_its_page_in_ukrainian() -> None:
    assert (
        tmdb_url("tv", 777, "Рік") == "https://www.themoviedb.org/tv/777?language=uk-UA"
    )


def test_no_id_searches_by_title() -> None:
    assert (
        tmdb_url("movie", None, "Дюна")
        == "https://www.themoviedb.org/search?query=%D0%94%D1%8E%D0%BD%D0%B0&language=uk-UA"
    )


def test_unknown_kind_searches_by_title() -> None:
    assert (
        tmdb_url(None, None, "Dune Part Two")
        == "https://www.themoviedb.org/search?query=Dune%20Part%20Two&language=uk-UA"
    )


def test_search_escapes_query_separators() -> None:
    assert "query=A%26B%3Dc%20%23d&" in tmdb_url(None, None, "A&B=c #d")
