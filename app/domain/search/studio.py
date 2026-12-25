"""Студія озвучення з назви аудіодоріжки: чиста функція."""

import re

_BRACKETS = re.compile(r"\[([^\[\]]*)\]\s*$")
_CHANNELS = re.compile(r"\d\.\d")
_WORDS = re.compile(r"\w+")
_KIND = re.compile(r"^(\w+)\s*[-–—:]")
# Назва доріжки про звук чи вид озвучення, а не про студію: «AC3 5.1», «Stereo», «оригінальна доріжка».
_TECHNICAL = frozenset(
    [
        "ac3",
        "eac3",
        "ddp",
        "dd",
        "dts",
        "hd",
        "ma",
        "truehd",
        "atmos",
        "dolby",
        "digital",
        "aac",
        "flac",
        "opus",
        "mp3",
        "lpcm",
        "pcm",
        "mono",
        "stereo",
        "surround",
        "original",
        "ukrainian",
        "russian",
        "english",
        "default",
        "dvo",
        "mvo",
        "avo",
        "dub",
        "vo",
        "оригінал",
        "оригінальна",
        "оригінальний",
        "доріжка",
        "дубляж",
        "дубльований",
        "багатоголосий",
        "двоголосий",
        "одноголосий",
        "закадровий",
        "українська",
    ]
)


def studio_of(title: str | None) -> str | None:
    """Назва студії з назви доріжки; `None` — студії нема (назва технічна чи порожня).

    «DVO - Chewey, Moon [Glass Moon]» → «Glass Moon» (студія в дужках наприкінці); «Kachur» → «Kachur».
    Без дужок назва з видом озвучення й іменами («DVO - Chewey, Moon») студії не дає: це актори.
    """
    text = (title or "").strip()
    if (bracketed := _BRACKETS.search(text)) is not None:
        text = bracketed.group(1).strip()
    elif (kind := _KIND.match(text)) is not None and kind.group(
        1
    ).lower() in _TECHNICAL:
        return None
    if not text or _is_technical(text):
        return None
    return text


def _is_technical(text: str) -> bool:
    return bool(_CHANNELS.search(text)) or any(
        word in _TECHNICAL for word in _WORDS.findall(text.lower())
    )
