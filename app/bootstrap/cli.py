"""Команда `slate`."""

import argparse
from importlib.metadata import version


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="slate")
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {version('slate')}"
    )
    parser.parse_args(argv)
    parser.print_help()
