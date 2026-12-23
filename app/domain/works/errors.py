"""Помилки нотаток тайтлів."""

from domain.shared.errors import Conflict


class NoteChanged(Conflict):
    """Людина правила нотатку, яку вже встигли змінити: її ревізія застаріла."""

    code = "note_changed"

    def __init__(self) -> None:
        super().__init__("Нотатку вже змінили: перечитайте її й збережіть ще раз")
