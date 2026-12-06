"""The goldfish command."""

from __future__ import annotations

import sys

from goldfish.cli.commands import (
    cmd_cards,
    cmd_check,
    cmd_compare,
    cmd_serve,
    cmd_sim,
    cmd_static,
)
from goldfish.cli.parser import build_parser


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass
    args = build_parser().parse_args(argv)
    try:
        return {"cards": cmd_cards, "static": cmd_static, "sim": cmd_sim, "check": cmd_check, "compare": cmd_compare, "serve": cmd_serve}[args.cmd](args)
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
