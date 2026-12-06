"""Mana costs: parsing, adding and counting pips."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from goldfish.mana.colours import LETTER_BIT, letters_of, mask_of

_SYMBOL = re.compile(r"\{([^}]*)\}")


@dataclass(frozen=True, slots=True)
class Cost:
    """A parsed mana cost.

    `pips` are coloured (or {C}) requirements, each a mask of colours that can
    pay it. Generic mana is a plain count. Twobrid {2/W} is either one W pip or
    two generic. X counts as 1 each (an X spell is never cast for X = 0).
    Phyrexian pips are paid with life, which the sim does not track.
    """

    raw: str
    generic: int = 0
    pips: tuple[int, ...] = ()
    twobrid: tuple[int, ...] = ()
    x: int = 0
    phyrexian: int = 0
    snow: int = 0
    unknown: tuple[str, ...] = ()

    @property
    def min_total(self) -> int:
        return self.generic + self.x + len(self.pips) + len(self.twobrid)

    @property
    def colour_mask(self) -> int:
        m = 0
        for p in self.pips + self.twobrid:
            m |= p
        return m

    def reduced(self, amount: int) -> "Cost":
        if amount <= 0:
            return self
        return replace(self, generic=max(0, self.generic - amount))


def parse_cost(text: str | None) -> Cost | None:
    """Parse a Scryfall mana_cost string. Returns None for "no mana cost"."""
    if text is None or text.strip() == "":
        return None
    generic = x = phyrexian = snow = 0
    pips: list[int] = []
    twobrid: list[int] = []
    unknown: list[str] = []
    for sym in _SYMBOL.findall(text):
        s = sym.upper()
        if s.isdigit():
            generic += int(s)
        elif s in ("X", "Y", "Z"):
            x += 1
        elif s in LETTER_BIT:
            pips.append(LETTER_BIT[s])
        elif s == "S":
            snow += 1
            generic += 1
        elif "/" in s:
            parts = s.split("/")
            if "P" in parts:
                phyrexian += 1
            elif parts[0] == "2" and len(parts) == 2 and parts[1] in LETTER_BIT:
                twobrid.append(LETTER_BIT[parts[1]])
            elif all(p in LETTER_BIT for p in parts):
                pips.append(mask_of(parts))
            else:
                unknown.append(sym)
        else:
            unknown.append(sym)
    return Cost(
        raw=text,
        generic=generic,
        pips=tuple(sorted(pips, key=lambda m: (m.bit_count(), m))),
        twobrid=tuple(twobrid),
        x=x,
        phyrexian=phyrexian,
        snow=snow,
        unknown=tuple(unknown),
    )


def add_costs(costs) -> Cost | None:
    """One cost that pays for all of `costs` from the same pool (None entries are
    skipped). Paying the sum through the matcher is exact: it is the same as
    paying each cost in turn from one main phase's mana."""
    parts = [c for c in costs if c is not None]
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0]
    pips = [p for c in parts for p in c.pips]
    return Cost(
        raw="+".join(c.raw for c in parts),
        generic=sum(c.generic for c in parts),
        pips=tuple(sorted(pips, key=lambda m: (m.bit_count(), m))),
        twobrid=tuple(t for c in parts for t in c.twobrid),
        x=sum(c.x for c in parts),
        phyrexian=sum(c.phyrexian for c in parts),
        snow=sum(c.snow for c in parts),
        unknown=tuple(u for c in parts for u in c.unknown),
    )


def pip_counts(cost: Cost | None) -> dict[str, float]:
    """Coloured pip demand per colour. A hybrid pip counts 1/n to each colour."""
    out = {ch: 0.0 for ch in "WUBRGC"}
    if cost is None:
        return out
    for p in cost.pips + cost.twobrid:
        letters = letters_of(p)
        for ch in letters:
            out[ch] += 1.0 / len(letters)
    return out
