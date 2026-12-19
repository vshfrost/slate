"""`.strm` slate у теці бібліотеки: адреса стріму після зміни IP сервера."""

from pathlib import Path
from urllib.parse import parse_qs, urlsplit


def _own_address(line: str, old: str) -> bool:
    """Рядок slate: `http://<old>:<порт>/stream?link=…`; чужі рядки й адреси з іменем хоста — ні."""
    parts = urlsplit(line)
    return (
        parts.scheme == "http"
        and parts.hostname == old
        and parts.path == "/stream"
        and "link" in parse_qs(parts.query)
    )


class LocalStrmFiles:
    def replace_host(self, root: str, old: str, new: str) -> int:
        changed = 0
        for path in Path(root).rglob("*.strm"):
            try:
                text = path.read_text()
            except OSError, UnicodeDecodeError:
                continue
            line = text.strip()
            if "\n" in line or not _own_address(line, old):
                continue
            parts = urlsplit(line)
            port = f":{parts.port}" if parts.port else ""
            fixed = parts._replace(netloc=f"{new}{port}").geturl()
            # Запис на місці: власник, група й права файлу не міняються.
            path.write_text(fixed + text[len(text.rstrip()) :])
            changed += 1
        return changed
