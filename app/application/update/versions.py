"""Порядок версій релізів: `0.3.0` і кандидати `0.3.0rc1`."""

import re

_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:rc(\d+))?")


def version_key(version: str) -> tuple[int, ...]:
    """Ключ для порівняння: кандидат старший за попередній випуск, але молодший за свій випуск.

    Назва, що не схожа на версію, найменша.
    """
    match = _VERSION.fullmatch(version)
    if match is None:
        return (-1,)
    major, minor, patch, candidate = match.groups()
    return (
        int(major),
        int(minor),
        int(patch),
        0 if candidate else 1,
        int(candidate or 0),
    )
