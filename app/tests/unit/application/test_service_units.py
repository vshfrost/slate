"""Юніти systemd slate: склад, залежність від міграцій, користувач, налаштування, перезапуск."""

import pytest

from application.install.services import render_units, units_to_enable
from tests.support.units import Unit, parse_unit, values

SERVICES = ("slate-api", "slate-worker", "slate-telegram")


def unit(name: str) -> Unit:
    return parse_unit(render_units()[f"{name}.service"])


def test_slate_units_are_generated() -> None:
    assert sorted(render_units()) == [
        "slate-address.service",
        "slate-address.timer",
        "slate-api.service",
        "slate-migrate.service",
        "slate-telegram.service",
        "slate-torrserver-watch.service",
        "slate-torrserver-watch.timer",
        "slate-worker.service",
    ]


@pytest.mark.parametrize("name", SERVICES)
def test_service_waits_for_migrations_and_needs_them(name: str) -> None:
    parsed = unit(name)
    assert values(parsed, "Unit", "Requires") == ["slate-migrate.service"]
    assert "slate-migrate.service" in " ".join(values(parsed, "Unit", "After"))


def test_migrations_run_once_and_stay_active_for_dependants() -> None:
    parsed = unit("slate-migrate")
    assert values(parsed, "Service", "Type") == ["oneshot"]
    assert values(parsed, "Service", "RemainAfterExit") == ["yes"]
    assert values(parsed, "Service", "Restart") == []
    assert "/opt/slate/current/venv/bin/python -m bootstrap.migrate" in values(
        parsed, "Service", "ExecStart"
    )


@pytest.mark.parametrize("name", [*SERVICES, "slate-migrate"])
def test_service_runs_as_slate_and_reads_the_settings_file(name: str) -> None:
    parsed = unit(name)
    assert values(parsed, "Service", "User") == ["slate"]
    assert values(parsed, "Service", "Group") == ["slate"]
    assert values(parsed, "Service", "EnvironmentFile") == ["/etc/slate/slate.env"]


@pytest.mark.parametrize("name", SERVICES)
def test_service_restarts_after_a_crash(name: str) -> None:
    parsed = unit(name)
    assert values(parsed, "Service", "Restart") == ["on-failure"]
    assert values(parsed, "Service", "RestartSec") == ["5"]


@pytest.mark.parametrize("name", SERVICES)
def test_service_starts_with_the_system(name: str) -> None:
    assert values(unit(name), "Install", "WantedBy") == ["multi-user.target"]


@pytest.mark.parametrize(
    ("name", "module"),
    [
        ("slate-worker", "-m bootstrap.worker"),
        ("slate-telegram", "-m bootstrap.telegram"),
        (
            "slate-api",
            "-m uvicorn --factory bootstrap.api:create_app"
            " --host ${SLATE_API_HOST} --port ${SLATE_API_PORT}",
        ),
    ],
)
def test_service_starts_its_own_process_from_the_installed_venv(
    name: str, module: str
) -> None:
    assert values(unit(name), "Service", "ExecStart") == [
        f"/opt/slate/current/venv/bin/python {module}"
    ]


def test_api_listens_on_localhost_8000_unless_settings_say_otherwise() -> None:
    parsed = unit("slate-api")
    assert values(parsed, "Service", "Environment") == [
        "SLATE_API_HOST=127.0.0.1 SLATE_API_PORT=8000"
    ]


def test_initial_users_are_provisioned_right_after_migrations() -> None:
    assert values(unit("slate-migrate"), "Service", "ExecStart") == [
        "/opt/slate/current/venv/bin/python -m bootstrap.migrate",
        "/opt/slate/current/venv/bin/python -m bootstrap.users",
    ]


def test_address_check_runs_as_root_because_it_writes_the_settings_file() -> None:
    assert "slate-address.service" in render_units()
    parsed = parse_unit(render_units()["slate-address.service"])
    assert values(parsed, "Service", "Type") == ["oneshot"]
    assert values(parsed, "Service", "User") == []
    assert values(parsed, "Service", "ExecStart") == [
        "/opt/slate/current/venv/bin/python -m bootstrap.refresh_address"
    ]


def test_address_check_repeats_from_boot() -> None:
    assert "slate-address.timer" in render_units()
    parsed = parse_unit(render_units()["slate-address.timer"])
    assert values(parsed, "Timer", "OnBootSec") == ["2min"]
    assert values(parsed, "Timer", "OnUnitActiveSec") == ["5min"]
    assert values(parsed, "Install", "WantedBy") == ["timers.target"]


def test_telegram_is_enabled_only_for_the_telegram_channel() -> None:
    assert units_to_enable("telegram") == (
        "slate-api.service",
        "slate-worker.service",
        "slate-telegram.service",
        "slate-address.timer",
        "slate-torrserver-watch.timer",
    )
    assert units_to_enable(None) == (
        "slate-api.service",
        "slate-worker.service",
        "slate-address.timer",
        "slate-torrserver-watch.timer",
    )


def test_torrserver_check_runs_as_root_and_keeps_its_state_in_its_own_directory() -> (
    None
):
    units = render_units()
    assert "slate-torrserver-watch.service" in units
    parsed = parse_unit(units["slate-torrserver-watch.service"])
    assert values(parsed, "Service", "Type") == ["oneshot"]
    assert values(parsed, "Service", "User") == []
    assert values(parsed, "Service", "StateDirectory") == ["slate-torrserver-watch"]
    assert values(parsed, "Service", "ExecStart") == [
        "/opt/slate/current/venv/bin/python -m bootstrap.watch_torrserver"
    ]


def test_torrserver_check_repeats_every_minute_from_boot() -> None:
    units = render_units()
    assert "slate-torrserver-watch.timer" in units
    parsed = parse_unit(units["slate-torrserver-watch.timer"])
    assert values(parsed, "Timer", "OnBootSec") == ["2min"]
    assert values(parsed, "Timer", "OnUnitActiveSec") == ["1min"]
    assert values(parsed, "Install", "WantedBy") == ["timers.target"]


@pytest.mark.parametrize("name", ["slate-api", "slate-worker", "slate-telegram"])
def test_slate_services_do_not_get_rights_to_manage_systemd_units(name: str) -> None:
    text = render_units()[f"{name}.service"]
    for word in ("sudo", "systemctl", "polkit", "AmbientCapabilities", "User=root"):
        assert word not in text
