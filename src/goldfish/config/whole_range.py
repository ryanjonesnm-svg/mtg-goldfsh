"""Whole numbers, or ranges of them, as players type them: 5, "5", "4-6" or "4 to 6"."""

from __future__ import annotations

import re

RANGE_RE = re.compile(r"^\s*(\d+)\s*(?:(?:-|to)\s*(\d+)\s*)?$")


def parse_whole_range(value, what: str, example: str = "4-6") -> tuple[int, int] | None:
    """(low, high) for a whole number (low equals high) or a range of whole
    numbers. None or "" gives None. Anything else (4.5, "6-4", "abc", True)
    raises ValueError naming `what`."""
    if value is None or value == "":
        return None
    if isinstance(value, (list, tuple)) and len(value) == 2:
        lo, hi = (_whole_number(v, what, example) for v in value)
    elif isinstance(value, (bool, list, tuple)) or (isinstance(value, float) and not value.is_integer()):
        raise _bad(value, what, example)
    elif isinstance(value, (int, float)):
        lo = hi = int(value)
    else:
        m = RANGE_RE.match(str(value))
        if not m:
            raise _bad(value, what, example)
        lo, hi = int(m[1]), int(m[2]) if m[2] else int(m[1])
    if hi < lo:
        raise ValueError(f"{what} range must go from the lower number to the higher one, not {value!r}")
    return lo, hi


def format_whole_range(lo: int, hi: int) -> str:
    return str(lo) if lo == hi else f"{lo}-{hi}"


def _whole_number(v, what: str, example: str) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or (isinstance(v, float) and not v.is_integer()):
        raise _bad(v, what, example)
    return int(v)


def _bad(value, what: str, example: str) -> ValueError:
    return ValueError(f"{what} must be a whole number or a range such as {example}, not {value!r}")
