"""Фейковий Host для BDD: користувачі, файли й systemd у пам'яті, без root."""

from collections.abc import Sequence


class FakeHost:
    def __init__(self) -> None:
        self.users: set[str] = set()
        self.files: dict[str, str] = {}
        self.modes: dict[str, int] = {}
        self.enabled: set[str] = set()
        self.disabled: set[str] = set()
        # Порядок системних викликів: user, write:<шлях>, reload, enable:<ім'я>.
        self.calls: list[str] = []

    def user_exists(self, name: str) -> bool:
        return name in self.users

    def create_system_user(self, name: str) -> None:
        if name in self.users:  # useradd так і відповідає: код 9
            raise ValueError(f"користувач {name} уже є")
        self.calls.append(f"user:{name}")
        self.users.add(name)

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
