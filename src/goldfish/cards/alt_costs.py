"""Keywords that change how a spell is paid for: delve (exile cards from
your graveyard), convoke (tap creatures), improvise (tap artifacts), each
paying {1} of the generic cost, and affinity ("costs {1} less for each
artifact you control")."""

from __future__ import annotations

import re

from goldfish.cards.text import singular

AFFINITY_RE = re.compile(r"^affinity for (?P<what>[a-z]+)$")
HELPERS = ("delve", "convoke", "improvise")


def read_alt_costs(lines: list[str], notes: list[str]) -> tuple[str, str, set[int]]:
    """(helper, affinity, lines used): helper is "delve", "convoke" or
    "improvise" (or ""), affinity the type counted ("artifact") or ""."""
    helper, affinity, used = "", "", set()
    for i, line in enumerate(lines):
        if line in HELPERS:
            helper = line
            used.add(i)
            if line == "convoke":
                notes.append("convoke taps creatures for generic mana only, not for coloured mana")
        elif m := AFFINITY_RE.match(line):
            affinity = singular(m["what"])
            used.add(i)
    return helper, affinity, used


def describe_alt_costs(helper: str, affinity: str) -> list[str]:
    out = []
    if helper == "delve":
        out.append("delve: exiles cards from your graveyard to pay generic mana (as many as it can)")
    elif helper == "convoke":
        out.append("convoke: taps creatures to pay generic mana (summoning sick ones and those without mana first, only as many as needed)")
    elif helper == "improvise":
        out.append("improvise: taps artifacts without a mana ability to pay generic mana, only as many as needed")
    if affinity:
        out.append(f"costs {{1}} less for each {affinity} you control")
    return out
