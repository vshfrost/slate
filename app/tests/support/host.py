"""Фейковий Host для BDD: користувачі, файли й systemd у пам'яті, без root."""

from collections.abc import Sequence

from application.ports.host import ArchiveKind, HostError, ListeningProcess


def accounting_dropin(unit: str) -> str:
    """Де лежить доповнення обліку для служби; для екземпляра `postgresql@17-main` — спільне на шаблон."""
    base = "postgresql@.service" if unit.startswith("postgresql@") else unit
    return f"/etc/systemd/system/{base}.d/10-slate-accounting.conf"


class FakeHost:
    def __init__(self) -> None:
        self.users: set[str] = set()
        self.files: dict[str, str] = {}
        self.modes: dict[str, int] = {}
        self.enabled: set[str] = set()
        self.disabled: set[str] = set()
        # Порядок системних викликів: user, write:<шлях>, reload, enable:<ім'я>, install:<пакет> тощо.
        self.calls: list[str] = []
        self.packages: set[str] = set()
        self.homes: dict[str, str | None] = {}
        # Користувач → його групи (власна група з'являється разом із ним).
        self.groups: dict[str, set[str]] = {}
        # Текст помилки, з якою додавання користувача до групи падає.
        self.broken_groups: str | None = None
        self.started: set[str] = set()
        self.listening: dict[int, ListeningProcess] = {}
        self.downloads: dict[str, bytes] = {}
        self.unpacked: dict[str, bytes] = {}
        self.commands: list[tuple[str, ...]] = []
        self.stdins: list[str] = []
        self.database_exists = False
        # Пакет → текст помилки, з якою його встановлення падає.
        self.broken_packages: dict[str, str] = {}
        # Текст помилки для команд, яким передали stdin (SQL із паролем).
        self.broken_sql: str | None = None
        # Працюючі служби й ті з них, де облік диска й мережі вже діє (діє з (пере)запуску після доповнення).
        self.running: set[str] = set()
        self.counting: set[str] = set()
        self.postgres_instances: list[str] = []

    def user_exists(self, name: str) -> bool:
        return name in self.users

    def create_system_user(self, name: str, *, home: str | None = None) -> None:
        if name in self.users:  # useradd так і відповідає: код 9
            raise ValueError(f"користувач {name} уже є")
        self.calls.append(f"user:{name}")
        self.users.add(name)
        self.homes[name] = home
        self.groups[name] = {name}

    def user_in_group(self, user: str, group: str) -> bool:
        return group in self.groups.get(user, set())

    def add_user_to_group(self, user: str, group: str) -> None:
        if self.broken_groups is not None:
            raise HostError(self.broken_groups)
        self.calls.append(f"group:{user}:{group}")
        self.groups.setdefault(user, {user}).add(group)

    def read_file(self, path: str) -> str | None:
        return self.files.get(path)

    def write_file(self, path: str, content: str, *, mode: int) -> None:
        self.calls.append(f"write:{path}")
        self.files[path] = content
        self.modes[path] = mode

    def create_file_if_missing(self, path: str, content: str, *, mode: int) -> bool:
        if path in self.files:
            return False
        self.write_file(path, content, mode=mode)
        return True

    def reload_units(self) -> None:
        self.calls.append("reload")

    def enable_units(self, names: Sequence[str]) -> None:
        for name in names:
            self.calls.append(f"enable:{name}")
            self.enabled.add(name)
            self.disabled.discard(name)

    def disable_units(self, names: Sequence[str]) -> None:
        for name in names:
            self.calls.append(f"disable:{name}")
            self.disabled.add(name)
            self.enabled.discard(name)

    def start_units(self, names: Sequence[str]) -> None:
        for name in names:
            self.calls.append(f"start:{name}")
            self.started.add(name)
            if name not in self.running:
                self._launch(name)

    def restart_units(self, names: Sequence[str]) -> None:
        for name in names:
            self.calls.append(f"restart:{name}")
            self.started.add(name)
            self._launch(name)

    def _launch(self, name: str) -> None:
        self.running.add(name)
        self.counting.discard(name)
        if accounting_dropin(name) in self.files:
            self.counting.add(name)

    def file_exists(self, path: str) -> bool:
        return path in self.files

    def package_installed(self, name: str) -> bool:
        return name in self.packages

    def install_packages(self, names: Sequence[str]) -> None:
        for name in names:
            if name in self.broken_packages:
                raise HostError(self.broken_packages[name])
            self.calls.append(f"install:{name}")
            self.packages.add(name)

    def run(self, command: Sequence[str], *, stdin: str | None = None) -> str:
        self.commands.append(tuple(command))
        self.calls.append(f"run:{command[0]}")
        if stdin is not None:
            self.stdins.append(stdin)
            if self.broken_sql is not None:
                raise HostError(self.broken_sql)
        joined = " ".join(command)
        if tuple(command[:2]) == ("systemctl", "list-units"):
            return "".join(
                f"{unit} loaded active running\n" for unit in self.postgres_instances
            )
        if tuple(command[:2]) == ("systemctl", "show"):
            return self._show(command[3:])
        if "SELECT 1 FROM pg_database" in joined:
            return "1\n" if self.database_exists else ""
        if "CREATE DATABASE" in joined:
            self.database_exists = True
        return ""

    def _show(self, units: Sequence[str]) -> str:
        blocks = []
        for unit in units:
            active = unit in self.running
            counted = unit in self.counting
            blocks.append(
                f"Id={unit}\nActiveState={'active' if active else 'inactive'}\n"
                f"IOReadBytes={'0' if counted else '[not set]'}\n"
                f"IPIngressBytes={'0' if counted else '[not set]'}\n"
            )
        return "\n".join(blocks)

    def fetch(self, url: str) -> bytes:
        self.calls.append(f"fetch:{url}")
        if url not in self.downloads:
            raise HostError(f"не вдалося завантажити {url}")
        return self.downloads[url]

    def unpack(self, data: bytes, dest: str, *, archive: ArchiveKind) -> None:
        self.calls.append(f"unpack:{dest}")
        self.unpacked[dest] = data
        self.files[dest] = f"<{archive}>"

    def port_owner(self, port: int) -> ListeningProcess | None:
        return self.listening.get(port)
