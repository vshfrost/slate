"""Спільне для сценаріїв майстра `slate setup`: фейкові мережа, фаєрвол і прості кроки."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from application.ports.setup import FirewallRule, LanAddress
from application.setup.wizard import Step, StepContext
from infrastructure.setup.env_file import EnvFile
from infrastructure.setup.prompts import ScriptedPrompter


@dataclass
class Session:
    """Один запуск майстра: файл налаштувань, відповіді, вивід і журнал виконаних кроків."""

    env_path: Path
    answers: dict[str, str | bool | list[str]] = field(default_factory=dict)
    output: list[str] = field(default_factory=list)
    ran: list[str] = field(default_factory=list)
    error: Exception | None = None

    @property
    def settings(self) -> EnvFile:
        return EnvFile(self.env_path)

    def prompter(self) -> ScriptedPrompter:
        return ScriptedPrompter(self.answers, self.output.append)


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


class FakeUfw:
    """Підроблений `ufw`: запам'ятовує правила й віддає їх у `ufw status`."""

    def __init__(self, existing: Mapping[int, str] | None = None) -> None:
        self.rules: list[FirewallRule] = [
            FirewallRule(source, port) for port, source in (existing or {}).items()
        ]
        self.commands: list[list[str]] = []

    def __call__(self, args: list[str]) -> str:
        self.commands.append(args)
        if args == ["status"]:
            lines = ["Status: active", "", "To  Action  From", "--  ------  ----"]
            lines += [
                f"{rule.port}/tcp                   ALLOW       {rule.source}"
                for rule in self.rules
            ]
            return "\n".join(lines) + "\n"
        if args[:1] == ["allow"]:
            # allow from <source> to any port <port> proto tcp
            self.rules.append(FirewallRule(args[2], int(args[6])))
            return "Rule added\n"
        raise AssertionError(f"неочікувана команда ufw: {args}")
