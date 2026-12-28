"""Крапка «нове» на постері: та сама, що на стіні борди (`.wall-dot`, docs/web-board/README.md#крапка-в-jellyfin).

Усі розміри — частки ширини постера: центр 10% від лівого краю й 10,6% від нижнього, діаметр 3,7%, обвід 0,6%, далі сяйво.
"""

import io

from PIL import Image, ImageDraw, ImageFilter

_FILL = (197, 154, 255, 255)  # #c59aff
_OUTLINE = (36, 22, 58, 187)  # #24163abb
_GLOW = (132, 58, 255, 186)  # #843affba
_SCALE = 4  # крапка малюється вчетверо більшою й стискається: рівний край

_CENTER_X, _CENTER_Y = 0.10, 0.106
_DIAMETER, _OUTLINE_WIDTH, _GLOW_SPREAD = 0.037, 0.006, 0.014

_FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG"}


class PillowPosterDot:
    def apply(self, image: bytes, content_type: str) -> tuple[bytes, str]:
        with Image.open(io.BytesIO(image)) as source:
            base = source.convert("RGBA")
            width, height = base.size
            radius = _DIAMETER * width / 2
            center = (_CENTER_X * width, height - _CENTER_Y * width)
            base.alpha_composite(_layer(base.size, center, radius, width))
            kind = content_type if content_type in _FORMATS else "image/png"
            out = io.BytesIO()
            if kind == "image/jpeg":
                base.convert("RGB").save(out, "JPEG", quality=95)
            else:
                base.save(out, "PNG")
            return out.getvalue(), kind


def _layer(
    size: tuple[int, int], center: tuple[float, float], radius: float, width: int
) -> Image.Image:
    outline = _OUTLINE_WIDTH * width
    spread = _GLOW_SPREAD * width
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    # Сяйво: розмите коло під крапкою.
    glow = Image.new("RGBA", size, (0, 0, 0, 0))
    _disc(glow, center, radius + outline + spread / 2, _GLOW)
    layer.alpha_composite(glow.filter(ImageFilter.GaussianBlur(spread / 2)))
    _disc(layer, center, radius + outline, _OUTLINE)
    _disc(layer, center, radius, _FILL)
    return layer


def _disc(
    layer: Image.Image,
    center: tuple[float, float],
    radius: float,
    color: tuple[int, int, int, int],
) -> None:
    """Коло з рівним краєм: малюється в збільшеному вікні й стискається."""
    pad = int(radius) + 2
    left, top = int(center[0]) - pad, int(center[1]) - pad
    side = pad * 2
    big = Image.new("RGBA", (side * _SCALE, side * _SCALE), (0, 0, 0, 0))
    cx, cy = (center[0] - left) * _SCALE, (center[1] - top) * _SCALE
    ImageDraw.Draw(big).ellipse(
        (
            cx - radius * _SCALE,
            cy - radius * _SCALE,
            cx + radius * _SCALE,
            cy + radius * _SCALE,
        ),
        fill=color,
    )
    patch = big.resize((side, side), Image.Resampling.LANCZOS)
    layer.alpha_composite(
        patch, (max(left, 0), max(top, 0)), (max(-left, 0), max(-top, 0))
    )
