"""Файли `.torrent` для BDD: bencode без бібліотек, hash рахується окремо від коду slate."""

import hashlib
from typing import Any

TRACKER = "http://tracker.example/announce?passkey=sekret0123456789"
GB = 1024**3


def bencode(value: Any) -> bytes:
    if isinstance(value, bool):
        raise TypeError("bool не кодується")
    if isinstance(value, int):
        return b"i%de" % value
    if isinstance(value, str):
        value = value.encode()
    if isinstance(value, bytes):
        return b"%d:%s" % (len(value), value)
    if isinstance(value, list):
        return b"l" + b"".join(bencode(item) for item in value) + b"e"
    return (
        b"d"
        + b"".join(bencode(k) + bencode(v) for k, v in sorted(value.items()))
        + b"e"
    )


def torrent_file(
    name: str, files: list[tuple[str, int]], *, announce: str = TRACKER
) -> bytes:
    """Файл `.torrent`: один файл — `name`, кілька — тека `name` з файлами."""
    info: dict[str, object] = {"name": name, "piece length": 16384, "pieces": b"x" * 20}
    if len(files) == 1 and files[0][0] == name:
        info["length"] = files[0][1]
    else:
        info["files"] = [
            {"length": size, "path": path.split("/")} for path, size in files
        ]
    return bencode({"announce": announce, "announce-list": [[announce]], "info": info})


def hash_of(content: bytes) -> str:
    """hash роздачі: SHA-1 значення `info`, знайденого простим пошуком у власному файлі."""
    start = content.index(b"4:infod") + len(b"4:info")
    return hashlib.sha1(  # noqa: S324 (так рахується hash роздачі)
        content[start : content.rindex(b"e")]
    ).hexdigest()
