"""Правки файлу налаштувань `slate.env`."""


def _key(line: str, *, commented: bool) -> str | None:
    text = line.strip()
    if text.startswith("#"):
        if not commented:
            return None
        text = text[1:].strip()
    key, separator, _ = text.partition("=")
    return key.strip() if separator else None


def has_setting(text: str, key: str) -> bool:
    """Чи є в файлі розкоментований рядок `KEY=значення`."""
    return any(_key(line, commented=False) == key for line in text.splitlines())


def setting(text: str, key: str) -> str | None:
    """Значення розкоментованого рядка `KEY=значення`."""
    return next(
        (
            line.partition("=")[2].strip()
            for line in text.splitlines()
            if _key(line, commented=False) == key
        ),
        None,
    )


def with_setting(text: str, key: str, value: str) -> str:
    """Підставляє `KEY=value`: замість розкоментованого чи закоментованого рядка, інакше в кінець."""
    lines = text.splitlines()
    for commented in (False, True):
        for index, line in enumerate(lines):
            if _key(line, commented=commented) == key:
                lines[index] = f"{key}={value}"
                return "\n".join(lines) + "\n"
    return "\n".join([*lines, f"{key}={value}"]) + "\n"
