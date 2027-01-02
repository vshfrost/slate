"""Адреса сторінки роздачі: ключі й сесії прибрано, робочі параметри цілі, чужі схеми й логіни не проходять."""

import pytest

from domain.search.page_url import safe_page_url


@pytest.mark.parametrize(
    "name",
    [
        "sid",
        "passkey",
        "apikey",
        "token",
        "auth",
        "key",
        "SID",
        "PassKey",
        "ApiKey",
        "Token",
        "AUTH",
        "Key",
    ],
)
def test_a_secret_parameter_is_removed_and_the_rest_stays(name: str) -> None:
    raw = f"https://toloka.to/viewtopic.php?t=123&{name}=s3cret&x=2"
    assert safe_page_url(raw) == "https://toloka.to/viewtopic.php?t=123&x=2"


def test_the_only_secret_parameter_leaves_no_question_mark() -> None:
    assert safe_page_url("https://toloka.to/t1234?sid=abc") == "https://toloka.to/t1234"


def test_several_secret_parameters_are_all_removed() -> None:
    raw = "https://tracker.example/d?sid=1&id=77&passkey=2&token=3"
    assert safe_page_url(raw) == "https://tracker.example/d?id=77"


def test_the_id_parameter_stays() -> None:
    raw = "https://knaben.org/torrent?id=77"
    assert safe_page_url(raw) == raw


def test_the_t_parameter_stays() -> None:
    raw = "https://nnmclub.to/forum/viewtopic.php?t=9"
    assert safe_page_url(raw) == raw


def test_a_name_that_only_contains_a_secret_word_stays() -> None:
    raw = "https://tracker.example/d?keyword=dune&author=1"
    assert safe_page_url(raw) == raw


def test_the_rest_of_the_address_is_not_rewritten() -> None:
    raw = "https://tracker.example/a%20b/d?q=a%20b&sid=1&t=1#top"
    assert safe_page_url(raw) == "https://tracker.example/a%20b/d?q=a%20b&t=1#top"


def test_a_plain_http_address_passes() -> None:
    assert (
        safe_page_url("http://tracker.example/d?id=1")
        == "http://tracker.example/d?id=1"
    )


@pytest.mark.parametrize(
    "raw",
    [
        "ftp://tracker.example/d?id=1",
        "magnet:?xt=urn:btih:aa",
        "javascript:alert(1)",
        "//tracker.example/d?id=1",
        "tracker.example/d?id=1",
    ],
)
def test_a_scheme_other_than_http_and_https_gives_nothing(raw: str) -> None:
    assert safe_page_url(raw) == ""


@pytest.mark.parametrize(
    "raw",
    [
        "https://user:pass@tracker.example/d?id=1",
        "https://user@tracker.example/d?id=1",
        "http://:pass@tracker.example/d",
    ],
)
def test_an_address_with_a_login_or_password_gives_nothing(raw: str) -> None:
    assert safe_page_url(raw) == ""


@pytest.mark.parametrize("raw", ["", "   ", None, 5, ["https://x/y"]])
def test_an_empty_or_not_text_address_gives_nothing(raw: object) -> None:
    assert safe_page_url(raw) == ""
