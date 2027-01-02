"""Помилки налаштувань."""

from domain.shared.errors import Conflict


class SettingsChanged(Conflict):
    """Людина правила налаштування, які вже встигли змінити: її ревізія застаріла."""

    code = "settings_changed"

    def __init__(self) -> None:
        super().__init__("Налаштування вже змінили: перечитайте їх і збережіть ще раз")


class CheckRunning(Conflict):
    """Перевірка трекера вже йде: друга одночасно не стартує."""

    code = "test_running"
