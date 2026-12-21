"""Версія релізу з git-тегу. Лише stdlib: `infra/release/bundle.sh` запускає модуль напряму, поза venv."""

import re
import sys
from importlib import metadata

# Версія в pyproject.toml у репозиторії; `infra/release/bundle.sh` підставляє на її місце тег.
UNRELEASED = "0.0.0"
_NUMBER = r"(?:0|[1-9][0-9]*)"
_TAG = re.compile(rf"v?({_NUMBER}\.{_NUMBER}\.{_NUMBER})(?:-rc({_NUMBER}))?")


def installed_version() -> str:
    """Версія встановленого пакета slate; без релізу (код із репозиторію) — `dev`."""
    try:
        found = metadata.version("slate")
    except metadata.PackageNotFoundError:
        return "dev"
    return "dev" if found == UNRELEASED else found


def version_from_tag(tag: str) -> str:
    """`v1.2.0` → `1.2.0`, `v1.2.0-rc1` → `1.2.0rc1` (запис версії Python)."""
    match = _TAG.fullmatch(tag)
    if match is None:
        raise ValueError(f"тег має бути vX.Y.Z або vX.Y.Z-rcN, а не {tag!r}")
    release, candidate = match.groups()
    return release if candidate is None else f"{release}rc{candidate}"


if __name__ == "__main__":
    try:
        version = version_from_tag(sys.argv[1])
    except (IndexError, ValueError) as error:
        sys.exit(f"версія: {error}")
    sys.stdout.write(f"{version}\n")
