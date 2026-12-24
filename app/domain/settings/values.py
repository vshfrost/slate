"""Налаштування пошуку й перегляду, що живуть у базі: ключі, типові значення, перевірка нових значень."""

import re
from collections.abc import Sequence
from datetime import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from domain.shared.errors import InvalidValue

TRACKERS_OFF = "disabled_trackers"
WAIT_TIMES = "wait_times"
SERIES_TIMES = "series_times"
TIMEZONE = "timezone"
REMUX = "remux"
REMUX_DV = "remux_dv"
DOWNLOAD_LIMIT_GB = "download_limit_gb"
TV_DOLBY_VISION = "tv_dolby_vision"
TV_MAX_MBPS = "tv_max_mbps"
LANGUAGES = "languages"
MIN_QUALITY = "min_quality"
SCREENERS = "screeners"

PAIR = 2
DEFAULT_TIMES = (time(9), time(18))
DEFAULT_TIMEZONE = "Europe/Kyiv"
DEFAULT_DOWNLOAD_LIMIT_GB = 70
DEFAULT_TV_MAX_MBPS = 150
DEFAULT_LANGUAGES = ("uk", "ru")
DEFAULT_MIN_QUALITY = "1080p"

_CLOCK = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def _clock(field: str, raw: str) -> time:
    found = _CLOCK.match(raw)
    if found is None:
        raise InvalidValue(
            field, f"Час «{raw}» не підходить: пиши його як ГГ:ХХ, наприклад 09:00"
        )
    return time(int(found[1]), int(found[2]))


def parse_times(field: str, raw: object) -> tuple[time, ...]:
    """`09:00,18:00` чи список таких рядків → час за зростанням без повторів."""
    if isinstance(raw, str):
        items: Sequence[object] = [item for item in raw.split(",") if item.strip()]
    elif isinstance(raw, list | tuple):
        items = raw
    else:
        raise InvalidValue(field, "Час задається рядком чи списком ГГ:ХХ")
    if not items:
        raise InvalidValue(field, "Потрібен хоча б один час, наприклад 09:00")
    times = set()
    for item in items:
        if not isinstance(item, str):
            raise InvalidValue(field, f"Час «{item}» не підходить: пиши його як ГГ:ХХ")
        times.add(_clock(field, item.strip()))
    return tuple(sorted(times))


def parse_pair(field: str, raw: object) -> tuple[time, time]:
    """Рівно два різні часи ГГ:ХХ: так задають щоденні перевірки у формі."""
    if not isinstance(raw, list | tuple) or len(raw) != PAIR:
        raise InvalidValue(field, "Потрібні два часи ГГ:ХХ, наприклад 09:00 і 18:00")
    first, *rest = parse_times(field, list(raw))
    if not rest:
        raise InvalidValue(field, "Вкажіть два різні часи")
    return first, rest[0]


def parse_timezone(raw: object) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise InvalidValue(
            TIMEZONE, "Часову зону задай назвою IANA, наприклад Europe/Kyiv"
        )
    name = raw.strip()
    try:
        ZoneInfo(name)
    except ZoneInfoNotFoundError, ValueError:
        raise InvalidValue(TIMEZONE, f"Невідома часова зона: {name}") from None
    return name


def parse_flag(field: str, raw: object) -> bool:
    if not isinstance(raw, bool):
        raise InvalidValue(field, "Очікується true або false")
    return raw


def parse_trackers(raw: object) -> frozenset[str]:
    if not isinstance(raw, list | tuple) or not all(
        isinstance(name, str) and name.strip() for name in raw
    ):
        raise InvalidValue(
            TRACKERS_OFF, "Вимкнені трекери задаються списком назв, як у Prowlarr"
        )
    return frozenset(name.strip() for name in raw)


def parse_positive_int(field: str, raw: object) -> int:
    """Ціле число більше нуля: `0`, від'ємне, дробове (`2.5`), текст і прапорець не підходять."""
    if isinstance(raw, bool) or not isinstance(raw, int) or raw <= 0:
        raise InvalidValue(
            field, f"Потрібне ціле число більше нуля, а не «{raw}»: наприклад 70"
        )
    return raw


# Код мови ISO 639-1 → її довгі коди ISO 639-2 (термінологічний і бібліографічний): `uk` і `ukr` — одна мова.
_ISO_639 = """
aa aar|ab abk|ae ave|af afr|ak aka|am amh|an arg|ar ara|as asm|av ava|ay aym|az aze|ba bak|be bel|bg bul|bh bih|
bi bis|bm bam|bn ben|bo bod tib|br bre|bs bos|ca cat|ce che|ch cha|co cos|cr cre|cs ces cze|cu chu|cv chv|
cy cym wel|da dan|de deu ger|dv div|dz dzo|ee ewe|el ell gre|en eng|eo epo|es spa|et est|eu eus baq|fa fas per|
ff ful|fi fin|fj fij|fo fao|fr fra fre|fy fry|ga gle|gd gla|gl glg|gn grn|gu guj|gv glv|ha hau|he heb|hi hin|
ho hmo|hr hrv|ht hat|hu hun|hy hye arm|hz her|ia ina|id ind|ie ile|ig ibo|ii iii|ik ipk|io ido|is isl ice|it ita|
iu iku|ja jpn|jv jav|ka kat geo|kg kon|ki kik|kj kua|kk kaz|kl kal|km khm|kn kan|ko kor|kr kau|ks kas|ku kur|
kv kom|kw cor|ky kir|la lat|lb ltz|lg lug|li lim|ln lin|lo lao|lt lit|lu lub|lv lav|mg mlg|mh mah|mi mri mao|
mk mkd mac|ml mal|mn mon|mr mar|ms msa may|mt mlt|my mya bur|na nau|nb nob|nd nde|ne nep|ng ndo|nl nld dut|
nn nno|no nor|nr nbl|nv nav|ny nya|oc oci|oj oji|om orm|or ori|os oss|pa pan|pi pli|pl pol|ps pus|pt por|
qu que|rm roh|rn run|ro ron rum|ru rus|rw kin|sa san|sc srd|sd snd|se sme|sg sag|si sin|sk slk slo|sl slv|
sm smo|sn sna|so som|sq sqi alb|sr srp|ss ssw|st sot|su sun|sv swe|sw swa|ta tam|te tel|tg tgk|th tha|ti tir|
tk tuk|tl tgl|tn tsn|to ton|tr tur|ts tso|tt tat|tw twi|ty tah|ug uig|uk ukr|ur urd|uz uzb|ve ven|vi vie|
vo vol|wa wln|wo wol|xh xho|yi yid|yo yor|za zha|zh zho chi|zu zul
"""


def _language_codes() -> dict[str, str]:
    codes = {}
    for entry in _ISO_639.replace("\n", "").split("|"):
        short, *long = entry.split()
        for code in (short, *long):
            codes[code] = short
    return codes


_LANGUAGE_CODES = _language_codes()
QUALITIES = ("4K", "1080p", "720p")


def short_language(code: str) -> str | None:
    """Код мови будь-якого вигляду (`ukr`, `UK`, `fre`) → короткий ISO 639-1; невідомий — `None`."""
    return _LANGUAGE_CODES.get(code.strip().lower())


def parse_languages(raw: object) -> tuple[str, ...]:
    """Список кодів мов у порядку пошуку → короткі коди ISO 639-1 без повторів: `uk` і `ukr` — одна мова."""
    if not isinstance(raw, list | tuple):
        raise InvalidValue(
            LANGUAGES, "Мови задаються списком кодів, наприклад [uk, ru, en]"
        )
    if not raw:
        raise InvalidValue(LANGUAGES, "Потрібно вибрати хоча б одну мову, наприклад uk")
    found: dict[str, None] = {}
    for item in raw:
        short = (
            _LANGUAGE_CODES.get(item.strip().lower()) if isinstance(item, str) else None
        )
        if short is None:
            raise InvalidValue(
                LANGUAGES, f"Невідомий код мови «{item}»: пиши його як uk, ru чи en"
            )
        found[short] = None
    return tuple(found)


def parse_quality(raw: object) -> str:
    """Найнижча якість: `4K`, `1080p` чи `720p` (регістр не важливий)."""
    if isinstance(raw, str):
        for quality in QUALITIES:
            if raw.strip().lower() == quality.lower():
                return quality
    raise InvalidValue(MIN_QUALITY, "Найнижча якість — 4K, 1080p або 720p")
