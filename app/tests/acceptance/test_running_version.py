"""Версія, яку `/version` показує у чаті: джерело (test 1), встановлений реліз, Docker, код без релізу (test 2)."""

from importlib import metadata

import pytest

from bootstrap.settings import Settings
from bootstrap.version import installed_version

DATABASE_URL = "postgresql+psycopg://u:p@h/db"


def _installed(monkeypatch: pytest.MonkeyPatch, version: str | None) -> None:
    def fake(name: str) -> str:
        assert name == "slate"
        if version is None:
            raise metadata.PackageNotFoundError(name)
        return version

    monkeypatch.setattr(metadata, "version", fake)


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SLATE_VERSION", raising=False)
    monkeypatch.setenv("SLATE_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("SLATE_CHAT_CHANNEL", "telegram")
    monkeypatch.setenv("SLATE_TELEGRAM_BOT_TOKEN", "1:token")
    monkeypatch.setenv("SLATE_TELEGRAM_CHAT_ID", "-1")


@pytest.mark.parametrize("release", ["0.2.0", "0.3.0rc1"])
def test_version_is_taken_from_installed_release(
    monkeypatch: pytest.MonkeyPatch, release: str
) -> None:
    _installed(monkeypatch, release)
    assert installed_version() == release


def test_package_without_release_number_is_dev(monkeypatch: pytest.MonkeyPatch) -> None:
    _installed(monkeypatch, "0.0.0")
    assert installed_version() == "dev"


def test_package_not_installed_is_dev(monkeypatch: pytest.MonkeyPatch) -> None:
    _installed(monkeypatch, None)
    assert installed_version() == "dev"


def test_chat_version_is_installed_release_after_install(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _installed(monkeypatch, "0.2.0")
    assert Settings().version == "0.2.0"


def test_chat_version_is_new_release_after_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _installed(monkeypatch, "0.3.0")
    assert Settings().version == "0.3.0"


def test_chat_version_is_previous_release_after_rollback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _installed(monkeypatch, "0.2.0")
    assert Settings().version == "0.2.0"


def test_docker_build_version_wins_over_package(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _installed(monkeypatch, "0.2.0")
    monkeypatch.setenv("SLATE_VERSION", "e2e-build-7")
    assert installed_version() == "0.2.0"
    assert Settings().version == "e2e-build-7"


def test_run_from_code_without_release_is_dev(monkeypatch: pytest.MonkeyPatch) -> None:
    _installed(monkeypatch, "0.0.0")
    assert installed_version() == "dev"
    assert Settings().version == "dev"
