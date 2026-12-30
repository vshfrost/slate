"""Постер для картки Telegram: кадр 16:9, постер цілий посередині, боки — його ж розмита копія.

Telegram сам задає ширину повідомлення, а вертикальний постер вужчий за текст, тож картинку роблять широкою.
"""

import io

from PIL import Image, ImageFilter, ImageOps

FRAME = (1280, 720)
_BLUR = 40
_QUALITY = 90
# Усе, що Pillow не зміг прочитати чи вважає бомбою розпаковки: картка йде без постера.
UNREADABLE = (OSError, ValueError, Image.DecompressionBombError)


def poster_frame(image: bytes) -> bytes:
    """JPEG 1280×720; `UNREADABLE` — це не картинка."""
    with Image.open(io.BytesIO(image)) as source:
        poster = source.convert("RGB")
    frame = ImageOps.fit(poster, FRAME, Image.Resampling.LANCZOS).filter(
        ImageFilter.GaussianBlur(_BLUR)
    )
    whole = ImageOps.contain(poster, FRAME, Image.Resampling.LANCZOS)
    frame.paste(whole, ((FRAME[0] - whole.width) // 2, (FRAME[1] - whole.height) // 2))
    out = io.BytesIO()
    frame.save(out, "JPEG", quality=_QUALITY)
    return out.getvalue()
