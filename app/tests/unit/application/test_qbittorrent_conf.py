"""`qBittorrent.conf`: пароль PBKDF2 і злиття з наявним конфігом."""

import base64
import hashlib

from application.setup.qbittorrent_conf import hash_password, merge

SALT = bytes(range(16))


def _expected_hash(password: str, salt: bytes) -> str:
    derived = hashlib.pbkdf2_hmac("sha512", password.encode(), salt, 100_000, dklen=64)
    return (
        f"@ByteArray({base64.b64encode(salt).decode()}:"
        f"{base64.b64encode(derived).decode()})"
    )


def _merge(
    existing: str | None,
    password: str = "s3cret-pass",  # noqa: S107
    salt: bytes = SALT,
) -> str:
    return merge(
        existing,
        port=8080,
        user="slate",
        password=password,
        save_path="/srv/media/downloads",
        salt=salt,
    )


def test_password_is_pbkdf2_sha512_with_salt_in_byte_array() -> None:
    assert hash_password("s3cret-pass", SALT) == _expected_hash("s3cret-pass", SALT)


def test_new_conf_has_port_user_password_and_save_path() -> None:
    conf = _merge(None).splitlines()
    assert "[Preferences]" in conf
    assert "WebUI\\Port=8080" in conf
    assert "WebUI\\Username=slate" in conf
    assert f'WebUI\\Password_PBKDF2="{_expected_hash("s3cret-pass", SALT)}"' in conf
    assert "Downloads\\SavePath=/srv/media/downloads" in conf


def test_password_is_not_in_the_conf_in_plain_text() -> None:
    assert "s3cret-pass" not in _merge(None)


def test_other_preferences_and_sections_are_kept() -> None:
    existing = (
        "[BitTorrent]\nSession\\Port=51413\n\n"
        "[Preferences]\nConnection\\PortRangeMin=51413\nWebUI\\Username=admin\n"
    )
    conf = _merge(existing).splitlines()
    assert "Session\\Port=51413" in conf
    assert "Connection\\PortRangeMin=51413" in conf
    assert "WebUI\\Username=slate" in conf
    assert "WebUI\\Username=admin" not in conf


def test_same_password_keeps_the_stored_hash_so_the_conf_does_not_change() -> None:
    first = _merge(None)
    assert _merge(first, salt=bytes(reversed(range(16)))) == first


def test_another_password_gets_a_new_hash() -> None:
    first = _merge(None)
    second = _merge(first, password="another-pass")  # noqa: S106
    assert _expected_hash("another-pass", SALT) in second
    assert _expected_hash("s3cret-pass", SALT) not in second
