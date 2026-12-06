"""Cost reducers (Tier 2): "<which> spells you cast cost {N} less to cast."

Read: a colour (Ruby Medallion), card types (Foundry Inspector, Goblin
Electromancer's instants and sorceries), noncreature or historic spells, a
creature type (Goblin Warchief) and the creature type chosen as it enters
(Herald's Horn, Urza's Incubator). Only the generic part of a cost goes down,
as in the rules. A reducer that grows ("for each"), counts only some spells a
turn, or takes off coloured mana is noted and left out."""

from __future__ import annotations

import re

from goldfish.cards.effect_model import CostReduction
from goldfish.mana.colours import B, G, R, U, W

COLOUR_WORDS = {"white": W, "blue": U, "black": B, "red": R, "green": G}
TYPE_WORDS = ("artifact", "creature", "enchantment", "instant", "sorcery", "planeswalker", "legendary", "kindred", "battle")
REDUCE_RE = re.compile(
    r"^(?P<what>[a-z ,]*?)\bspells(?P<yours> you cast)?(?P<chosen> of the chosen type)? cost \{(?P<n>\d+)\} less to cast(?P<rest>.*)$"
)
CHOSEN_RE = re.compile(r"^as cardname enters, choose a creature type\.?$")


def read_cost_reductions(lines: list[str], notes: list[str]) -> tuple[list[CostReduction], set[int]]:
    """The reductions a permanent gives while on the battlefield, and the lines read."""
    out: list[CostReduction] = []
    used: set[int] = set()
    for i, line in enumerate(lines):
        m = REDUCE_RE.match(line)
        if not m:
            if re.search(r"spells? [^.]*cost[s]? [^.]*less to cast", line) and not line.startswith(("this spell", "cardname")):
                notes.append(f"cost reduction not modelled: '{line[:70]}'")
                used.add(i)
            continue
        used.add(i)
        rest = m["rest"].strip(" .")
        if rest:
            notes.append(f"cost reduction with a condition not modelled: '{line[:70]}'")
            continue
        r = _which(m["what"], int(m["n"]), bool(m["chosen"]))
        if r is None:
            notes.append(f"cost reduction for spells the engine cannot pick out: '{line[:70]}'")
            continue
        out.append(r)
        if r.chosen_type:
            used |= {j for j, ln in enumerate(lines) if CHOSEN_RE.match(ln)}
    return out, used


def _which(what: str, n: int, chosen: bool) -> CostReduction | None:
    words = [w for w in re.split(r"[ ,]+", what.replace(" and ", " ").replace(" or ", " ")) if w]
    colours, types, not_types, subtypes = 0, set(), set(), set()
    colourless = False
    for w in words:
        if w in COLOUR_WORDS:
            colours |= COLOUR_WORDS[w]
        elif w == "colorless":
            colourless = True
        elif w in TYPE_WORDS:
            types.add(w)
        elif w == "historic":
            types |= {"artifact", "legendary", "saga"}
        elif w.startswith("non") and w[3:] in TYPE_WORDS:
            not_types.add(w[3:])
        elif re.fullmatch(r"[a-z]+", w) and w not in ("multicolored", "monocolored", "other", "the", "first", "each"):
            subtypes.add(w)
        else:
            return None
    return CostReduction(n, colours=colours, colourless=colourless, types=frozenset(types), not_types=frozenset(not_types),
                         subtypes=frozenset(subtypes), chosen_type=chosen)
