"""Юніти TorrServer, Prowlarr, FlareSolverr і qbittorrent-nox: користувач, команда, порт, автозапуск."""

import pytest

from application.install.service_units import render_service_units
from tests.support.units import Unit, parse_unit, values

NAMES = (
    "torrserver.service",
    "prowlarr.service",
    "flaresolverr.service",
    "qbittorrent-nox.service",
)
RUN_AS = {
    "torrserver.service": "torrserver",
    "prowlarr.service": "prowlarr",
    "flaresolverr.service": "flaresolverr",
    "qbittorrent-nox.service": "qbittorrent",
}


def unit(name: str) -> Unit:
    return parse_unit(render_service_units()[name])


def test_four_units_are_generated() -> None:
    assert sorted(render_service_units()) == sorted(NAMES)


@pytest.mark.parametrize("name", NAMES)
def test_each_service_runs_as_its_own_user(name: str) -> None:
    assert values(unit(name), "Service", "User") == [RUN_AS[name]]
    assert values(unit(name), "Service", "Group") == [RUN_AS[name]]


@pytest.mark.parametrize("name", NAMES)
def test_each_service_restarts_on_failure_and_starts_at_boot(name: str) -> None:
    parsed = unit(name)
    assert values(parsed, "Service", "Restart") == ["on-failure"]
    assert values(parsed, "Install", "WantedBy") == ["multi-user.target"]
    assert "network-online.target" in " ".join(values(parsed, "Unit", "After"))


def test_torrserver_listens_on_8090_and_keeps_its_data_in_its_own_directory() -> None:
    (command,) = values(unit("torrserver.service"), "Service", "ExecStart")
    assert command.startswith("/opt/slate/services/torrserver/TorrServer ")
    assert "--port 8090" in command
    assert "--path /var/lib/torrserver" in command


def test_prowlarr_keeps_its_data_in_its_own_directory_and_opens_no_browser() -> None:
    (command,) = values(unit("prowlarr.service"), "Service", "ExecStart")
    assert command.startswith("/opt/slate/services/prowlarr/Prowlarr/Prowlarr ")
    assert "-nobrowser" in command
    assert "-data=/var/lib/prowlarr" in command


def test_flaresolverr_listens_on_8191() -> None:
    parsed = unit("flaresolverr.service")
    (command,) = values(parsed, "Service", "ExecStart")
    assert command == "/opt/slate/services/flaresolverr/flaresolverr/flaresolverr"
    assert "PORT=8191" in " ".join(values(parsed, "Service", "Environment"))


def test_qbittorrent_confirms_the_legal_notice_and_listens_on_8080() -> None:
    (command,) = values(unit("qbittorrent-nox.service"), "Service", "ExecStart")
    assert command.startswith("/usr/bin/qbittorrent-nox ")
    assert "--confirm-legal-notice" in command
    assert "--webui-port=8080" in command
    assert "--profile=/var/lib/qbittorrent" in command


def test_qbittorrent_creates_files_writable_for_its_group() -> None:
    assert values(unit("qbittorrent-nox.service"), "Service", "UMask") == ["0002"]


@pytest.mark.parametrize("name", [n for n in NAMES if n != "qbittorrent-nox.service"])
def test_other_services_keep_the_default_umask(name: str) -> None:
    assert values(unit(name), "Service", "UMask") == []
