"""`slate install`: кроки по черзі, прогрес, зупинка з поясненням."""

from collections.abc import Callable, Mapping

from application.install import service_units as units
from application.install.artifacts import PINNED, Artifact
from application.install.loader import StepLoader
from application.install.plan import PlanItem, make_plan
from application.install.qbittorrent_port import (
    foreign_owner,
    free_port,
    installed_port,
)
from application.install.services import (
    ENV_FILE,
    UNIT_DIR,
    ChatChannel,
    InstallServices,
)
from application.install.steps import Step, StepContext, build_steps
from application.ports.host import Host, HostError

_RETRY = (
    "Усунь причину й повтори: sudo slate install — він пропустить уже встановлене "
    "й продовжить із цього кроку."
)


class InstallError(Exception):
    """Установлення зупинено; текст — для людини: що сталося й як повторити."""


def _is_debian_13(os_release: str | None) -> bool:
    values = dict(
        line.split("=", 1) for line in (os_release or "").splitlines() if "=" in line
    )
    return (
        values.get("ID", "").strip('"') == "debian"
        and values.get("VERSION_ID", "").strip('"') == "13"
    )


class InstallAll:
    def __init__(
        self,
        host: Host,
        report: Callable[[str], None],
        new_password: Callable[[], str],
        artifacts: Mapping[str, Artifact] = PINNED,
        loader: StepLoader | None = None,
    ) -> None:
        self._host = host
        self._report = report
        self._new_password = new_password
        self._artifacts = artifacts
        self._loader = loader

    def execute(self, channel: ChatChannel | None = None) -> None:
        host = self._host
        if not _is_debian_13(host.read_file("/etc/os-release")):
            raise InstallError(
                "Підтримується лише Debian 13 (amd64); на цьому сервері інша система. "
                "Нічого не змінено."
            )
        qbit_port, moved = self._qbittorrent_port()
        steps = build_steps(self._artifacts, qbit_port)
        done = {
            step.key
            for step in steps
            if step.is_done is not None and step.is_done(host)
        }
        self._check_ports([step for step in steps if step.key not in done])
        if moved is not None:
            self._report(moved)
        context = StepContext(host, channel, self._artifacts, self._new_password)
        loader = self._loader
        try:
            for item, step in zip(make_plan(steps, done), steps, strict=True):
                self._run_step(item, step, context)
        finally:
            if loader is not None:
                loader.close()
        if (advice := InstallServices(host).restart_advice()) is not None:
            self._report(advice)

    def _qbittorrent_port(self) -> tuple[int, str | None]:
        """Порт qBittorrent і, якщо його довелося змінити з типового, пояснення для людини."""
        host = self._host
        settings = host.read_file(ENV_FILE) or ""
        unit = host.read_file(f"{UNIT_DIR}/{units.QBITTORRENT}") or ""
        if (installed := installed_port(settings, unit)) is not None:
            return installed, None
        default = units.QBITTORRENT_PORT
        if (owner := foreign_owner(host, default)) is None:
            return default, None
        taken = {
            port.number for step in build_steps(self._artifacts) for port in step.ports
        }
        if (port := free_port(host, settings, taken)) is None:
            raise InstallError(
                f"Порт {default} зайнятий, а вільного порту для qBittorrent не знайшлося. "
                "Нічого не змінено."
            )
        return port, (
            f"Порт {default} зайнятий (процес {owner.name}, pid {owner.pid}): "
            f"qBittorrent ставлю на порт {port}."
        )

    def _run_step(self, item: PlanItem, step: Step, context: StepContext) -> None:
        loader = self._loader
        label = f"[{item.number}/{item.total}] {item.title}"
        if item.action == "skip":
            if loader is None:
                self._report(f"{label}: уже встановлено, пропускаю")
            else:
                loader.finish(label, "пропущено")
            return
        if loader is None:
            self._report(f"{label}: встановлюю")
        else:
            loader.begin(label)
        try:
            step.run(context)
        except HostError as error:
            if loader is not None:
                loader.finish(label, "помилка")
            raise InstallError(
                f"Крок {item.number} з {item.total} «{item.title}» не вдався: {error}.\n"
                f"Уже встановлені кроки лишаються. {_RETRY}"
            ) from error
        if loader is None:
            self._report(f"{label}: готово")
        else:
            loader.finish(label, "готово")

    def _check_ports(self, pending: list[Step]) -> None:
        """Чужий процес на порту кроку — зупинка до першої зміни на сервері."""
        for step in pending:
            for port in step.ports:
                owner = self._host.port_owner(port.number)
                if owner is not None and owner.name not in port.owners:
                    raise InstallError(
                        f"Порт {port.number} потрібен для {port.service}, але його вже слухає "
                        f"процес {owner.name} (pid {owner.pid}). Нічого не змінено. "
                        f"Зупини цей процес або звільни порт і повтори: sudo slate install."
                    )
