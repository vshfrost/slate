"""Перезапуск служб slate наприкінці `slate setup`."""

import subprocess


class SystemctlLauncher:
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
        alive = subprocess.run(  # noqa: S603
            ["systemctl", "is-active", "--quiet", unit],  # noqa: S607
            check=False,
        )
        return None if alive.returncode == 0 else "юніт не active після запуску"
