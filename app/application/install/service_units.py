"""Юніти systemd сервісів, які `slate install` ставить поруч зі slate."""


def render_service_units() -> dict[str, str]:
    """Ім'я файлу юніта → його текст."""
    raise NotImplementedError
