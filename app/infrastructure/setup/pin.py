"""Пароль користувача `tv` для телевізора."""

import secrets

_DIGITS = 6


def random_pin() -> str:
    """Шість випадкових цифр: їх легко набрати пультом."""
    return f"{secrets.randbelow(10**_DIGITS):0{_DIGITS}d}"
