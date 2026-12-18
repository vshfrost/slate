"""Кроки для features/setup_params.feature."""

import pytest
from pytest_bdd import parsers, scenarios, then, when

from application.setup.steps import build_steps
from application.setup.wizard import Setup, SetupError
from bootstrap.settings import Settings
from infrastructure.setup.firewall import UfwFirewall
from infrastructure.setup.folders import LocalFolders
from tests.support.setup import FakeNetwork, FakeUfw, Session

scenarios("features/setup_params.feature")


@when('запускають крок "params"')
def run_params(session: Session) -> None:
    steps = build_steps(FakeNetwork([]), LocalFolders(), UfwFirewall(FakeUfw()))
    try:
        Setup(steps, session.prompter(), session.settings).run("params")
    except SetupError as error:
        session.error = error


@then(parsers.parse('у файлі налаштувань є "{text}"'))
def env_contains(session: Session, text: str) -> None:
    assert text in session.env_path.read_text().splitlines()


@then("налаштування slate читають ці значення")
def settings_read(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    written = session.settings.read()
    for key, value in written.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("SLATE_DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    # Канал чату у цих налаштуваннях не з цього кроку: щоб Settings зібрався, задаємо будь-який повний.
    monkeypatch.setenv("SLATE_CHAT_CHANNEL", "telegram")
    monkeypatch.setenv("SLATE_TELEGRAM_BOT_TOKEN", "1:token")
    monkeypatch.setenv("SLATE_TELEGRAM_CHAT_ID", "-1")
    settings = Settings()
    assert settings.timezone == written["SLATE_TIMEZONE"]
    assert settings.download_limit_gb == int(written["SLATE_DOWNLOAD_LIMIT_GB"])
    assert settings.tv_dolby_vision == (written["SLATE_TV_DOLBY_VISION"] == "true")
    assert settings.tv_max_mbps == int(written["SLATE_TV_MAX_MBPS"])
    assert settings.remux_dv_convert == (written["SLATE_REMUX_DV_CONVERT"] == "true")
