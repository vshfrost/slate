"""Hash роздачі й позначка «вже є» (чисті функції)."""

import base64
import re
from collections.abc import Mapping, Set

# Назва тимчасового торента перевірки: такий торент не вважається «вже на стрімі».
CHECK_TITLE = "slate-check"
# Категорія qBittorrent наших скачувань: прогрес і видалення діють лише на неї.
DOWNLOAD_CATEGORY = "slate"

_BTIH = re.compile(r"xt=urn:btih:([0-9a-z]+)", re.IGNORECASE)


def magnet_hash(link: str) -> str:
    """hash (40 hex, нижній регістр) з magnet-лінка; не magnet чи нечитабельний — порожньо."""
    match = _BTIH.search(link) if link.startswith("magnet:") else None
    if match is None:
        return ""
    value = match[1]
    if re.fullmatch(r"[0-9a-f]{40}", value, re.IGNORECASE):
        return value.lower()
    if re.fullmatch(r"[a-z2-7]{32}", value, re.IGNORECASE):
        return base64.b32decode(value.upper()).hex()
    return ""


def owned_label(
    info_hash: str, streaming: Set[str], downloads: Mapping[str, float]
) -> str:
    """Скачування головніше за стрім: його прогрес каже, скачано чи ще качається."""
    if not info_hash:
        return ""
    progress = downloads.get(info_hash)
    if progress is not None:
        if progress >= 1:
            return "✅ скачано"
        # 0.29 * 100 = 28.999… → 29
        return f"✅ качається {int(progress * 100 + 1e-6)}%"
    return "✅ вже на стрімі" if info_hash in streaming else ""
