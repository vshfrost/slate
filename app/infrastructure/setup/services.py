"""Перезапуск служб slate наприкінці `slate setup`."""

import subprocess

from application.setup.wizard import SetupError


class SystemctlLauncher:
    def enable(self, unit: str) -> None:
        try:
            subprocess.run(  # noqa: S603 — фіксовані аргументи
                ["systemctl", "enable", unit],  # noqa: S607
                check=True,
                capture_output=True,
            )
        except (OSError, subprocess.CalledProcessError) as error:
            raise SetupError(
                f"Не вдалося ввімкнути {unit} ({type(error).__name__}). Перевір: systemctl status {unit}"
            ) from None

    def restart(self, unit: str) -> str | None:
        """`systemctl restart`, потім перевірка, що юніт живий; причина помилки — коротко, без виводу команди."""
        try:
            subprocess.run(  # noqa: S603 — фіксовані аргументи
                ["systemctl", "restart", unit],  # noqa: S607
                check=True,
                capture_output=True,
            )
        except FileNotFoundError:
            return "systemctl не знайдено"
        except subprocess.CalledProcessError as error:
            return f"systemctl завершився з кодом {error.returncode}"
        # `oneshot`-юніти (slate-migrate) після успіху лишаються active (RemainAfterExit).
        return None if self.is_active(unit) else "юніт не active після запуску"

    def is_active(self, unit: str) -> bool:
        try:
            state = subprocess.run(  # noqa: S603 — фіксовані аргументи
                ["systemctl", "is-active", "--quiet", unit],  # noqa: S607
                check=False,
            )
        except FileNotFoundError:
            return False
        return state.returncode == 0

    def stop(self, unit: str) -> None:
        try:
            subprocess.run(  # noqa: S603
                ["systemctl", "stop", unit],  # noqa: S607
                check=True,
                capture_output=True,
            )
        except (OSError, subprocess.CalledProcessError) as error:
            raise SetupError(
                f"Не вдалося зупинити {unit} ({type(error).__name__}). Перевір: systemctl status {unit}"
            ) from None
