"""Мітка в теці бібліотеки: порожню теку Jellyfin вважає недоступною й не прибирає з неї картки."""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

MARKER = ".slate-keep"  # прихований файл Jellyfin за твір не бере


def keep_scanned(folder: Path) -> None:
    """Кличуть перед видаленням. Мітка — лише в непорожню теку: порожня чи відсутня може бути
    непримонтованим диском, і з міткою Jellyfin прибрав би всі її картки.

    Збій запису видалення не зупиняє.
    """
    try:
        if folder.is_dir() and any(folder.iterdir()):
            (folder / MARKER).touch()
    except OSError as error:
        logger.warning("Мітку в теці бібліотеки не записано: %s", type(error).__name__)
