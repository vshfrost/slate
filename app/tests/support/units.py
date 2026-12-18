"""Розбір тексту юніта systemd для тестів: секція → список (ключ, значення), повторні ключі зберігаються."""

Unit = dict[str, list[tuple[str, str]]]


def parse_unit(text: str) -> Unit:
    unit: Unit = {}
    section: list[tuple[str, str]] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = unit.setdefault(line[1:-1], [])
        elif section is not None and "=" in line:
            key, _, value = line.partition("=")
            section.append((key.strip(), value.strip()))
        else:
            raise ValueError(f"не схоже на юніт: {raw!r}")
    return unit


def values(unit: Unit, section: str, key: str) -> list[str]:
    return [v for k, v in unit.get(section, []) if k == key]
