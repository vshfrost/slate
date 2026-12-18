"""Правки файлу налаштувань `slate.env`."""


def has_setting(text: str, key: str) -> bool:
    """Чи є в файлі розкоментований рядок `KEY=значення`."""
    raise NotImplementedError


def with_setting(text: str, key: str, value: str) -> str:
    """Підставляє `KEY=value`: замість розкоментованого чи закоментованого рядка, інакше в кінець."""
    raise NotImplementedError
