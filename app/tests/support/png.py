"""Мінімальний PNG для тестів крапки: однотонна картинка й читання пікселів (8 біт, RGB чи RGBA)."""

import struct
import zlib
from dataclasses import dataclass

_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _chunk(kind: bytes, body: bytes) -> bytes:
    return (
        struct.pack(">I", len(body))
        + kind
        + body
        + struct.pack(">I", zlib.crc32(kind + body))
    )


def solid(width: int, height: int, rgb: tuple[int, int, int]) -> bytes:
    """PNG RGB одного кольору."""
    row = b"\x00" + bytes(rgb) * width
    return (
        _SIGNATURE
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(row * height))
        + _chunk(b"IEND", b"")
    )


@dataclass(frozen=True, slots=True)
class Pixels:
    width: int
    height: int
    rows: list[bytes]
    step: int  # байтів на піксель: 3 (RGB) чи 4 (RGBA)

    def at(self, x: int, y: int) -> tuple[int, int, int]:
        offset = x * self.step
        return tuple(self.rows[y][offset : offset + 3])  # type: ignore[return-value]


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def read(data: bytes) -> Pixels:
    assert data[:8] == _SIGNATURE, "не PNG"
    position, header, packed = 8, b"", b""
    while position < len(data):
        (length,) = struct.unpack(">I", data[position : position + 4])
        kind = data[position + 4 : position + 8]
        body = data[position + 8 : position + 8 + length]
        if kind == b"IHDR":
            header = body
        elif kind == b"IDAT":
            packed += body
        position += 12 + length
    width, height, depth, color = struct.unpack(">IIBB", header[:10])
    assert depth == 8, "лише 8 біт"
    assert color in (2, 6), "лише RGB чи RGBA"
    step = 3 if color == 2 else 4
    raw, size, rows = zlib.decompress(packed), width * step, []
    previous = bytes(size)
    for index in range(height):
        start = index * (size + 1)
        mode, line = raw[start], bytearray(raw[start + 1 : start + 1 + size])
        for i in range(size):
            left = line[i - step] if i >= step else 0
            up = previous[i]
            corner = previous[i - step] if i >= step else 0
            base = (0, left, up, (left + up) // 2, _paeth(left, up, corner))[mode]
            line[i] = (line[i] + base) & 0xFF
        previous = bytes(line)
        rows.append(previous)
    return Pixels(width, height, rows, step)
