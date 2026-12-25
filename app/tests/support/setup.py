"""Спільне для сценаріїв майстра `slate setup`: фейкові мережа, фаєрвол і прості кроки."""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from application.ports.setup import (
    ChecklistResult,
    ChecklistRow,
    FirewallRule,
    LanAddress,
)
from application.setup.wizard import Step, StepContext
from infrastructure.setup.env_file import EnvFile
from infrastructure.setup.prompts import ScriptedPrompter


class FakeDatabaseSettings:
    """Налаштування в базі без бази: значення лежать у словнику, як їх бачить майстер (рядки)."""

    keys = frozenset(
        {
            "SLATE_TIMEZONE",
            "SLATE_DOWNLOAD_LIMIT_GB",
            "SLATE_TV_DOLBY_VISION",
            "SLATE_TV_MAX_MBPS",
            "SLATE_REMUX_DV_CONVERT",
        }
    )

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def read(self) -> Mapping[str, str]:
        return dict(self.values)

    def update(self, values: Mapping[str, str]) -> None:
        assert set(values) <= self.keys, (
            f"у базу нема що писати: {set(values) - self.keys}"
        )
        self.values.update(values)


@dataclass
class ListKeys:
    """Що людина робить у списку з позначками: ставить чи знімає позначки, потім Enter (на рядку дії) чи Ctrl+C."""

    toggles: list[str] = field(default_factory=list)
    action: str | None = None
    interrupt: bool = False


@dataclass
class Session:
    """Один запуск майстра: файл налаштувань, відповіді, вивід і журнал виконаних кроків."""

    env_path: Path
    answers: dict[str, str | bool | list[str]] = field(default_factory=dict)
    output: list[str] = field(default_factory=list)
    ran: list[str] = field(default_factory=list)
    # Ключі питань, які майстер поставив людині (з відповіддю чи з типовим значенням).
    asked: list[str] = field(default_factory=list)
    # Ключі питань, поставлених з прихованим вводом (`ask_secret`) і з видимим (`ask`).
    hidden: list[str] = field(default_factory=list)
    visible: list[str] = field(default_factory=list)
    error: Exception | None = None
    interrupted: bool = False
    # Дії людини в списках з позначками по черзі; порожньо — термінал не інтерактивний.
    lists: list[ListKeys] = field(default_factory=list)
    # Підписи рядків кожного показаного списку (рядки, потім додаткові).
    shown: list[list[str]] = field(default_factory=list)
    database: FakeDatabaseSettings = field(default_factory=FakeDatabaseSettings)

    @property
    def settings(self) -> EnvFile:
        return EnvFile(self.env_path)

    def prompter(self) -> ScriptedPrompter:
        return RecordingPrompter(
            self.answers,
            self.output.append,
            self.asked,
            self.hidden,
            self.visible,
            self.lists,
            self.shown,
        )


class RecordingPrompter(ScriptedPrompter):
    """Відповіді з файлу плюс запис, про що майстер питав."""

    def __init__(
        self,
        answers: Mapping[str, str | bool | list[str]],
        write: Callable[[str], None],
        asked: list[str],
        hidden: list[str] | None = None,
        visible: list[str] | None = None,
        lists: list[ListKeys] | None = None,
        shown: list[list[str]] | None = None,
    ) -> None:
        super().__init__(answers, write)
        self._lists = lists if lists is not None else []
        self._shown = shown if shown is not None else []
        self._log = asked
        self._hidden = hidden if hidden is not None else []
        self._visible = visible if visible is not None else []

    def checklist(
        self,
        key: str,
        heading: str,
        rows: Sequence[ChecklistRow],
        actions: Sequence[str] = (),
    ) -> ChecklistResult | None:
        if not self._lists:
            return None
        self._log.append(key)
        self._shown.append([row.label for row in rows] + list(actions))
        keys = self._lists.pop(0)
        if keys.interrupt:
            raise KeyboardInterrupt
        marked = {row.label: row.marked for row in rows}
        for name in keys.toggles:
            if not next(row.fixed for row in rows if row.label == name):
                marked[name] = not marked[name]
        action = None if keys.action is None else list(actions).index(keys.action)
        return ChecklistResult(tuple(marked[row.label] for row in rows), action)

    def ask(self, key: str, text: str, default: str | None = None) -> str:
        self._log.append(key)
        self._visible.append(key)
        return super().ask(key, text, default)

    def ask_secret(self, key: str, text: str) -> str:
        self._log.append(key)
        self._hidden.append(key)
        return super().ask_secret(key, text)

    def confirm(self, key: str, text: str, *, default: bool = True) -> bool:
        self._log.append(key)
        return super().confirm(key, text, default=default)


def simple_steps(session: Session) -> list[Step]:
    """Два кроки без ефектів на хості: `alpha` (ALPHA) і `beta` (BETA, секрет TOKEN)."""

    def alpha(ctx: StepContext) -> None:
        session.ran.append("alpha")
        ctx.save({"ALPHA": ctx.ask("ALPHA", "Значення alpha", "a0")})

    def beta(ctx: StepContext) -> None:
        session.ran.append("beta")
        ctx.save(
            {
                "BETA": ctx.ask("BETA", "Значення beta", "b0"),
                "TOKEN": ctx.secret("TOKEN", "Токен"),
            }
        )

    return [
        Step("alpha", "Перший", ("ALPHA",), alpha),
        Step("beta", "Другий", ("BETA", "TOKEN"), beta, secret_keys=("TOKEN",)),
    ]


class FakeNetwork:
    def __init__(self, addresses: list[LanAddress]) -> None:
        self._addresses = addresses

    def lan_addresses(self) -> list[LanAddress]:
        return self._addresses

    def default_route_address(self) -> LanAddress | None:
        return self._addresses[0] if self._addresses else None


@dataclass
class FakeIp:
    """Підроблена команда `ip -j`: інтерфейси з адресами й таблиця типових маршрутів."""

    # (інтерфейс, "адреса/префікс", видана за DHCP)
    interfaces: list[tuple[str, str, bool]] = field(default_factory=list)
    # (інтерфейс, метрика) типових маршрутів
    default_routes: list[tuple[str, int]] = field(default_factory=list)
    calls: list[list[str]] = field(default_factory=list)

    def __call__(self, args: list[str]) -> str:
        self.calls.append(args)
        if "addr" in args:
            return json.dumps(
                [
                    {
                        "ifname": name,
                        "addr_info": [
                            {
                                "family": "inet",
                                "local": spec.partition("/")[0],
                                "prefixlen": int(spec.partition("/")[2]),
                                "scope": "global",
                                "valid_life_time": 86399 if dhcp else 4294967295,
                            }
                        ],
                    }
                    for name, spec, dhcp in self.interfaces
                ]
            )
        if "route" in args:
            return json.dumps(
                [
                    {"dst": "default", "dev": name, "metric": metric}
                    for name, metric in self.default_routes
                ]
            )
        raise AssertionError(f"неочікувана команда ip: {args}")


@dataclass
class FakeFolders:
    made: dict[str, tuple[str, str, int]] = field(default_factory=dict)

    def ensure(self, path: str, *, owner: str, group: str, mode: int) -> None:
        self.made[path] = (owner, group, mode)


@dataclass
class FakeSystem:
    zone: str | None = "Europe/Kyiv"
    free: float = 500.0

    def timezone(self) -> str | None:
        return self.zone

    def free_gb(self, path: str) -> float:
        return self.free


@dataclass
class FakePorts:
    """Порти сервера: які з них уже слухає якась програма."""

    busy: set[int] = field(default_factory=set)

    def is_busy(self, port: int) -> bool:
        return port in self.busy


@dataclass
class FakeServices:
    restarts: int = 0

    def restart(self) -> None:
        self.restarts += 1


class FakeUfw:
    """Підроблений `ufw`: запам'ятовує правила й віддає їх у `ufw status`."""

    def __init__(
        self, existing: Mapping[int, str] | None = None, *, active: bool = True
    ) -> None:
        self.active = active
        self.rules: list[FirewallRule] = [
            FirewallRule(source, port) for port, source in (existing or {}).items()
        ]
        self.commands: list[list[str]] = []

    def __call__(self, args: list[str]) -> str:
        self.commands.append(args)
        if args == ["status"]:
            if not self.active:
                return "Status: inactive\n"
            lines = ["Status: active", "", "To  Action  From", "--  ------  ----"]
            lines += [
                f"{rule.port}/{rule.proto}                   ALLOW       {rule.source}"
                for rule in self.rules
            ]
            return "\n".join(lines) + "\n"
        if args[:1] == ["allow"]:
            # allow from <source> to any port <port> proto <tcp|udp>
            rule = FirewallRule(args[2], int(args[6]), args[8])
            if rule in self.rules:
                return "Skipping adding existing rule\n"
            self.rules.append(rule)
            return "Rule added\n"
        if args[:3] == ["--force", "delete", "allow"]:
            # --force delete allow from <source> to any port <port> proto <tcp|udp>
            rule = FirewallRule(args[4], int(args[8]), args[10])
            if rule not in self.rules:
                return "Could not delete non-existent rule\n"
            self.rules.remove(rule)
            return "Rule deleted\n"
        raise AssertionError(f"неочікувана команда ufw: {args}")
