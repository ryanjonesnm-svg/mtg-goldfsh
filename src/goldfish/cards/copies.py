"""Clones: "you may have cardname enter as a copy of any creature on the
battlefield" (Clone, Spark Double, Phyrexian Metamorph, Sculpting Steel).

A goldfish's opponents control nothing, so a clone copies one of your own
permanents (the engine picks the best one). What the "except" clause says is
read where it matters: "it isn't legendary" (the legend rule leaves it
alone) and "an additional +1/+1 counter". Types it gains are left out, and
abilities it gains ("except it has ...") or a limit on what it may copy
("with mana value less than or equal to ...") are noted.

Copies made by effects ("create a token that's a copy of", "copy that
spell") are part of the effect vocabulary (goldfish.cards.effect_text)."""

from __future__ import annotations

import re
from dataclasses import dataclass

CLONE_RE = re.compile(r"^you may have cardname enter as a copy of (?:any |a |an |another )?(?P<what>[a-z ,]+?) "
                      r"(?:on the battlefield|you control)(?P<rest>.*)$")
TYPES = {"creature", "artifact", "enchantment", "planeswalker", "equipment", "land", "nonland permanent", "permanent"}


@dataclass(frozen=True)
class Clone:
    """types: what it may copy (any of them; "permanent" for any nonland
    permanent); nonlegendary: "except it isn't legendary"; plus_counters:
    +1/+1 counters it enters with in addition."""

    types: frozenset[str]
    nonlegendary: bool = False
    plus_counters: int = 0

    def describe(self) -> str:
        what = " or ".join(sorted(self.types))
        extra = (", not legendary" if self.nonlegendary else "") + (
            f", with {self.plus_counters} more +1/+1 counter" if self.plus_counters else "")
        return f"enters as a copy of your best {what}{extra} (cast only when there is one to copy)"


def read_clone(lines: list[str], notes: list[str]) -> tuple[Clone | None, set[int]]:
    for i, line in enumerate(lines):
        if not (m := CLONE_RE.match(line.rstrip("."))):
            continue
        what = {w.strip() for w in re.split(r", or | or |, ", m["what"]) if w.strip()}
        if not what <= TYPES:
            notes.append(f"clone of something not modelled: '{m['what'][:40]}'")
            return None, {i}
        types = frozenset("permanent" if w in ("nonland permanent", "permanent") else w for w in what)
        rest = m["rest"]
        if "mana value less than" in rest or "mana value" in rest:
            notes.append("what it may copy is limited by mana value: not checked")
        if re.search(r"\bit has\b|\band has\b|\bit gains\b", rest):
            notes.append("abilities the copy gains are not modelled")
        plus = 1 if "additional +1/+1 counter" in rest else 0
        return Clone(types, "isn't legendary" in rest, plus), {i}
    return None, set()
