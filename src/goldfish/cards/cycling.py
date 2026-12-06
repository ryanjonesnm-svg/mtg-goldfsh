"""Cycling from hand: "cycling {2}" (discard it: draw a card) and
landcycling ("basic landcycling {1}", "plainscycling {2}", "landcycling
{2}": discard it: search for that kind of land and put it into your hand).

Typecycling for other card types ("wizardcycling") and a cycling cost with X
are noted and not used. "When you cycle it" triggers are noted elsewhere."""

from __future__ import annotations

import re

from goldfish.mana.cost import Cost, parse_cost

CYCLING_RE = re.compile(r"^(?P<kind>[a-z ]*?)cycling (?P<cost>(?:\{[^}]+\})+)$")
LAND_KINDS = ("basic land", "plains", "island", "swamp", "mountain", "forest", "land")


def read_cycling(lines: list[str], notes: list[str]) -> tuple[tuple[Cost, str] | None, set[int]]:
    """((cost, kind), lines used) or (None, ...): kind is "" for cycling,
    "basic" for basic landcycling, a basic land type, or "land"."""
    for i, line in enumerate(lines):
        if not (m := CYCLING_RE.match(line)):
            continue
        kind = m["kind"].strip()
        if kind and kind not in LAND_KINDS:
            notes.append(f"{kind}cycling not modelled")
            return None, {i}
        cost = parse_cost(m["cost"])
        if cost.x or cost.unknown:
            notes.append(f"cycling cost not modelled: {m['cost']}")
            return None, {i}
        return (cost, "basic" if kind == "basic land" else kind), {i}
    return None, set()


def describe_cycling(cycling: tuple[Cost, str] | None, spare: str = "") -> list[str]:
    """spare: when plain cycling is used ("land", "held" for removal or a
    card with no castable cost); empty when the card is cast instead."""
    if cycling is None:
        return []
    cost, kind = cycling
    raw = cost.raw.upper()
    if not kind:
        if spare == "land":
            return [f"cycling {raw}: cycled for a card at the end of your turn when it is a spare land (six lands or more, or enough for your hand)"]
        if spare == "held":
            return [f"cycling {raw}: cycled for a card at the end of your turn, since it is never cast"]
        return []  # cast instead: build notes it
    name = {"basic": "basic landcycling", "land": "landcycling"}.get(kind, f"{kind}cycling")
    what = {"basic": "a basic land", "land": "a land"}.get(kind, ("an " if kind[0] in "aeiou" else "a ") + kind.title())
    return [f"{name} {raw}: cycled for {what} into your hand when your hand has no land"]
